"""Orquestrador modular de avaliação quantitativa para reconstruções 3D projetadas.

Carrega os modelos YOLO e SAM, garante as máscaras Ground Truth das fotografias
reais e executa todas as estratégias registradas em ``src/metrics/strategies/``
sobre uma pasta de projeção 3D, exportando relatórios estruturados em JSON e CSV.
"""

import csv
import json
import logging
import threading
import time
from collections import defaultdict
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from src.formats import SUPPORTED_IMAGE_EXTENSIONS
from src.metrics.strategies import BaseMetric, EvaluationContext, discover_metrics
from src.metrics.utils.mask_extractor import MaskExtractor, imread_quiet
from src.utils.cleanup import safe_cleanup_session
from src.utils.execution_timer import format_duration, track_execution
from src.utils.progress import ProgressInfo

logger = logging.getLogger(__name__)


def _find_project_root() -> Path:
    """Localiza a raiz do repositório buscando pelo diretório ``resources/`` ou ``main.py``."""
    current = Path(__file__).resolve().parent
    for parent in (current, *current.parents):
        if (parent / "resources").is_dir() or (parent / "main.py").is_file():
            return parent
    return Path(__file__).resolve().parents[2]


def resolve_default_yolo_weights() -> Path:
    """Retorna o caminho padrão dos pesos treinados do YOLO em ``resources/models/yolo_best.pt``."""
    return _find_project_root() / "resources" / "models" / "yolo_best.pt"


def resolve_default_sam_weights() -> Path:
    """Retorna o caminho padrão dos pesos do SAM 2.1 em ``resources/models/sam2.1_b.pt``."""
    local_sam = _find_project_root() / "resources" / "models" / "sam2.1_b.pt"
    return local_sam if local_sam.is_file() else Path("sam2.1_b.pt")


def resolve_default_gt_cache_dir(real_dir: Path) -> Path:
    """Retorna o diretório de cache de máscaras Ground Truth para um conjunto de fotos reais."""
    return _find_project_root() / "resources" / "sam_gt_cache" / real_dir.name


def _infer_direction(label: str) -> str:
    """Infere a direção ideal da métrica a partir dos símbolos no rótulo."""
    if "↑" in label:
        return "maior_melhor"
    if "↓" in label:
        return "menor_melhor"
    return "referencia"


def _compute_stats(values: list[float]) -> dict[str, float]:
    """Calcula estatísticas descritivas (média, desvio padrão, mediana, min, max)."""
    if not values:
        return {"mean": 0.0, "std": 0.0, "median": 0.0, "min": 0.0, "max": 0.0}
    arr = np.asarray(values, dtype=np.float64)
    return {
        "mean": round(float(np.mean(arr)), 4),
        "std": round(float(np.std(arr)), 4),
        "median": round(float(np.median(arr)), 4),
        "min": round(float(np.min(arr)), 4),
        "max": round(float(np.max(arr)), 4),
    }


def _format_metrics_report(
    project_name: str,
    projection_dir: Path,
    real_dir: Path,
    n_views: int,
    agg_all: dict[str, list[float]],
    agg_1x: dict[str, list[float]],
    agg_uw: dict[str, list[float]],
    labels_map: dict[str, str],
    legend_entries: list[tuple[str, str]],
    elapsed_seconds: float,
) -> str:
    """Formata a tabela consolidada de resultados e a legenda das métricas para log/arquivo."""
    lines: list[str] = [
        "=" * 78,
        f"RELATÓRIO DE AVALIAÇÃO QUANTITATIVA 3D -> 2D | PROJETO: {project_name}",
        "=" * 78,
        f"Pasta da Projeção : {projection_dir}",
        f"Fotos Reais (GT)  : {real_dir}",
        f"Vistas Avaliadas  : {n_views}",
        f"Tempo Total       : {format_duration(elapsed_seconds)}",
        "-" * 78,
        f"{'Métrica (↑ maior melhor | ↓ menor melhor)':<42} | {'GERAL':>8} | {'Câm 1x':>8} | {'Câm UW':>8}",
        "-" * 78,
    ]

    for col_name, vals in agg_all.items():
        display_name = labels_map.get(col_name, col_name)
        m_all = float(np.mean(vals)) if vals else 0.0
        m_1x = float(np.mean(agg_1x[col_name])) if agg_1x[col_name] else 0.0
        m_uw = float(np.mean(agg_uw[col_name])) if agg_uw[col_name] else 0.0
        lines.append(
            f"{display_name:<42} | {m_all:>8.2f} | {m_1x:>8.2f} | {m_uw:>8.2f}"
        )

    lines.append("-" * 78)
    if legend_entries:
        lines.append("")
        lines.append("=== LEGENDA DAS MÉTRICAS ===")
        for label, desc in legend_entries:
            lines.append(f"• {label:<32} -> {desc}")

    return "\n".join(lines) + "\n"


def run_metrics(
    projection_dir: Path,
    real_dir: Path,
    output_project_dir: Path,
    yolo_weights_path: Path | None = None,
    sam_weights_path: Path | str | None = None,
    gt_masks_dir: Path | None = None,
    solid_object: bool = False,
    progress_callback: Callable[[ProgressInfo], None] | None = None,
    cancel_event: threading.Event | None = None,
) -> dict[str, Any]:
    """Executa todas as métricas de avaliação sobre uma pasta de projeção 3D.

    Cria ``output_project_dir`` (geralmente ``<destino>/<nome_do_projeto>``) e salva:
        - ``resumo_metricas.json``: Resumo estruturado (média, desvio, mediana, min, max)
          pronto para análise por IA e comparação entre experimentos.
        - ``resumo_metricas.csv``: Tabela consolidada com as médias por métrica e câmera.
        - ``detalhes_por_vista.csv``: Scores individuais por vista + linhas de média no final.

    Args:
        projection_dir: Diretório contendo as vistas projetadas (ex.: esquerda/ e direita/).
        real_dir: Diretório contendo as fotografias reais de referência (Ground Truth).
        output_project_dir: Diretório de saída onde os relatórios serão gravados.
        yolo_weights_path: Caminho opcional dos pesos YOLO (.pt); usa padrão se omitido.
        sam_weights_path: Caminho opcional dos pesos SAM 2.1; usa padrão se omitido.
        gt_masks_dir: Diretório opcional de cache das máscaras GT; usa cache padrão se omitido.
        solid_object: Se True, desativa a busca por cavidades/buracos internos.
        progress_callback: Função opcional chamada a cada vista processada com ProgressInfo.
        cancel_event: Evento de threading monitorado para interromper e limpar a sessão.

    Returns:
        Dicionário com ``success``, ``output_dir``, ``summary_json``, ``summary_csv``,
        ``details_csv``, ``evaluated_views``, ``summary_means`` e
        ``elapsed_seconds``.
    """
    if not projection_dir.is_dir():
        raise FileNotFoundError(
            f"Diretório de projeção não encontrado: '{projection_dir}'"
        )
    if not real_dir.is_dir():
        raise FileNotFoundError(
            f"Diretório de fotos reais não encontrado: '{real_dir}'"
        )

    weights = (
        Path(yolo_weights_path)
        if yolo_weights_path is not None
        else resolve_default_yolo_weights()
    )
    sam_weights = (
        sam_weights_path
        if sam_weights_path is not None
        else resolve_default_sam_weights()
    )
    resolved_gt_dir = (
        Path(gt_masks_dir)
        if gt_masks_dir is not None
        else resolve_default_gt_cache_dir(real_dir)
    )

    registry = discover_metrics()
    selected_metrics: list[BaseMetric] = [cls() for cls in registry.values()]

    labels_map: dict[str, str] = {}
    descriptions_map: dict[str, str] = {}
    legend_entries: list[tuple[str, str]] = []
    for metric in selected_metrics:
        for sub_key, (label, desc) in metric.descriptions.items():
            full_key = f"{metric.name}.{sub_key}"
            labels_map[full_key] = label
            descriptions_map[full_key] = desc
            legend_entries.append((label, desc))

    with track_execution(
        logger, f"Avaliação de Métricas ({output_project_dir.name})"
    ) as stats:
        try:
            logger.info("Carregando modelos YOLO e SAM 2.1 para segmentação...")
            extractor = MaskExtractor(
                yolo_weights_path=weights,
                sam_weights_path=sam_weights,
            )

            gt_files = extractor.ensure_ground_truth_masks(
                real_dir=real_dir,
                gt_masks_dir=resolved_gt_dir,
                status_callback=logger.info,
                cancel_event=cancel_event,
            )
            if not gt_files:
                raise ValueError(
                    f"Nenhuma máscara Ground Truth válida pôde ser gerada a partir de '{real_dir}'."
                )

            real_index: dict[str, Path] = {
                p.stem: p
                for p in real_dir.rglob("*")
                if p.is_file() and p.suffix.lower() in SUPPORTED_IMAGE_EXTENSIONS
            }
            render_index: dict[str, Path] = {
                p.stem.removeprefix("synth_"): p
                for p in projection_dir.rglob("*")
                if p.is_file() and p.suffix.lower() in SUPPORTED_IMAGE_EXTENSIONS
            }

            paired_items: list[tuple[Path, Path, Path]] = []
            for gt_path in gt_files:
                stem = gt_path.stem
                real_path = real_index.get(stem)
                render_path = render_index.get(stem)
                if real_path is not None and render_path is not None:
                    paired_items.append((gt_path, real_path, render_path))

            if not paired_items:
                raise ValueError(
                    "Nenhuma vista correspondente encontrada entre a pasta de projeção e as fotos reais."
                )

            agg_all: dict[str, list[float]] = defaultdict(list)
            agg_1x: dict[str, list[float]] = defaultdict(list)
            agg_uw: dict[str, list[float]] = defaultdict(list)
            yolo_confs_all: list[float] = []
            yolo_confs_1x: list[float] = []
            yolo_confs_uw: list[float] = []
            all_rows: list[dict[str, str | float]] = []

            total = len(paired_items)
            start_time = time.perf_counter()

            for idx, (gt_path, real_path, render_path) in enumerate(
                paired_items, start=1
            ):
                if cancel_event and cancel_event.is_set():
                    raise InterruptedError("CANCELLED_BY_USER")

                stem = gt_path.stem
                mask_gt = imread_quiet(gt_path, cv2.IMREAD_GRAYSCALE)
                real_bgr = imread_quiet(real_path)
                render_bgr = imread_quiet(render_path)
                if mask_gt is None or real_bgr is None or render_bgr is None:
                    continue

                if render_bgr.shape[:2] != mask_gt.shape:
                    render_bgr = cv2.resize(
                        render_bgr, (mask_gt.shape[1], mask_gt.shape[0])
                    )
                if real_bgr.shape[:2] != mask_gt.shape:
                    real_bgr = cv2.resize(
                        real_bgr, (mask_gt.shape[1], mask_gt.shape[0])
                    )

                ys, xs = np.where(mask_gt > 127)
                gt_bbox = (
                    [float(xs.min()), float(ys.min()), float(xs.max()), float(ys.max())]
                    if len(xs) > 0
                    else None
                )

                hole_pts = (
                    None
                    if solid_object
                    else extractor.find_hole_centroids(mask_gt, min_area=500)
                )
                mask_pred, pred_bbox, yolo_conf = extractor.extract_mask(
                    render_bgr, fallback_bbox=gt_bbox, negative_points=hole_pts
                )
                if mask_pred is None:
                    mask_pred = np.zeros_like(mask_gt)

                cam_type = (
                    "1x" if ("_1x" in stem or "direita" in str(gt_path)) else "uw"
                )
                conf_pct = round(yolo_conf * 100.0, 4)
                yolo_confs_all.append(conf_pct)
                (yolo_confs_1x if cam_type == "1x" else yolo_confs_uw).append(conf_pct)

                ctx = EvaluationContext(
                    view_name=stem,
                    camera_type=cam_type,
                    real_bgr=real_bgr,
                    render_bgr=render_bgr,
                    mask_gt=mask_gt,
                    mask_pred=mask_pred,
                    bbox_gt=gt_bbox,
                    bbox_pred=pred_bbox,
                    yolo_conf=yolo_conf,
                )

                row: dict[str, str | float] = {
                    "projeto": output_project_dir.name,
                    "vista": stem,
                    "camera": cam_type,
                    "yolo_confianca_pct": round(conf_pct, 2),
                }

                for metric in selected_metrics:
                    scores = metric.compute(ctx)
                    for k, v in scores.items():
                        full_key = f"{metric.name}.{k}"
                        agg_all[full_key].append(v)
                        if cam_type == "1x":
                            agg_1x[full_key].append(v)
                        else:
                            agg_uw[full_key].append(v)
                        row[full_key] = round(v, 4)

                all_rows.append(row)

                elapsed = time.perf_counter() - start_time
                eta = (elapsed / idx) * (total - idx) if idx < total else 0.0
                if progress_callback:
                    progress_callback(
                        ProgressInfo(
                            current=idx,
                            total=total,
                            current_item=render_path.name,
                            elapsed_seconds=round(elapsed, 2),
                            eta_seconds=round(eta, 2),
                        )
                    )

            if not all_rows:
                raise ValueError(
                    "Nenhuma vista válida pôde ser avaliada após a leitura das imagens."
                )

            output_project_dir.mkdir(parents=True, exist_ok=True)
            elapsed_now = round(time.perf_counter() - stats.start_time, 3)

            # 1. Relatório visual em .log
            report_text = _format_metrics_report(
                project_name=output_project_dir.name,
                projection_dir=projection_dir,
                real_dir=real_dir,
                n_views=len(all_rows),
                agg_all=agg_all,
                agg_1x=agg_1x,
                agg_uw=agg_uw,
                labels_map=labels_map,
                legend_entries=legend_entries,
                elapsed_seconds=elapsed_now,
            )
            # 2. Resumo estruturado em JSON (ideal para análise por IA e comparação)
            metrics_summary_payload: dict[str, Any] = {}
            summary_csv_rows: list[dict[str, str | float]] = []

            for full_key, vals in agg_all.items():
                label = labels_map.get(full_key, full_key)
                desc = descriptions_map.get(full_key, "")
                direction = _infer_direction(label)
                category = full_key.split(".", 1)[0]

                st_all = _compute_stats(vals)
                st_1x = _compute_stats(agg_1x[full_key])
                st_uw = _compute_stats(agg_uw[full_key])

                metrics_summary_payload[full_key] = {
                    "label": label,
                    "category": category,
                    "direction": direction,
                    "description": desc,
                    "geral": st_all,
                    "camera_1x": st_1x,
                    "camera_uw": st_uw,
                }

                summary_csv_rows.append(
                    {
                        "categoria": category,
                        "chave": full_key,
                        "metrica": label,
                        "direcao": direction,
                        "geral_media": st_all["mean"],
                        "geral_desvio_padrao": st_all["std"],
                        "geral_mediana": st_all["median"],
                        "cam_1x_media": st_1x["mean"],
                        "cam_uw_media": st_uw["mean"],
                        "descricao": desc,
                    }
                )

            summary_json_data = {
                "projeto": output_project_dir.name,
                "data_execucao": datetime.now().isoformat(timespec="seconds"),
                "configuracao": {
                    "pasta_projecao": str(projection_dir),
                    "pasta_fotos_reais": str(real_dir),
                    "objeto_macico": solid_object,
                    "total_vistas": len(all_rows),
                    "vistas_1x": len(yolo_confs_1x),
                    "vistas_uw": len(yolo_confs_uw),
                    "tempo_segundos": elapsed_now,
                },
                "deteccao_yolo": {
                    "geral": _compute_stats(yolo_confs_all),
                    "camera_1x": _compute_stats(yolo_confs_1x),
                    "camera_uw": _compute_stats(yolo_confs_uw),
                },
                "metricas": metrics_summary_payload,
            }

            summary_json_file = output_project_dir / "resumo_metricas.json"
            summary_json_file.write_text(
                json.dumps(summary_json_data, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )

            # 3. Tabela consolidada de médias em CSV
            summary_csv_file = output_project_dir / "resumo_metricas.csv"
            with summary_csv_file.open("w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(
                    f, fieldnames=list(summary_csv_rows[0].keys())
                )
                writer.writeheader()
                writer.writerows(summary_csv_rows)

            # 4. Detalhes por vista + linhas finais de média no CSV detalhado
            details_csv_file = output_project_dir / "detalhes_por_vista.csv"
            fieldnames = list(all_rows[0].keys())

            def _build_summary_row(
                tag: str,
                cam_label: str,
                confs: list[float],
                bucket: dict[str, list[float]],
            ) -> dict[str, str | float]:
                summary_r: dict[str, str | float] = {
                    "projeto": output_project_dir.name,
                    "vista": tag,
                    "camera": cam_label,
                    "yolo_confianca_pct": round(float(np.mean(confs)), 4)
                    if confs
                    else 0.0,
                }
                for key in agg_all:
                    summary_r[key] = (
                        round(float(np.mean(bucket[key])), 4) if bucket[key] else 0.0
                    )
                return summary_r

            rows_with_totals = [
                *all_rows,
                _build_summary_row("MEDIA_GERAL", "todas", yolo_confs_all, agg_all),
                _build_summary_row("MEDIA_CAM_1X", "1x", yolo_confs_1x, agg_1x),
                _build_summary_row("MEDIA_CAM_UW", "uw", yolo_confs_uw, agg_uw),
            ]

            with details_csv_file.open("w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=fieldnames)
                writer.writeheader()
                writer.writerows(rows_with_totals)

            for line in report_text.splitlines():
                logger.info(line)

            summary_means = {
                col_name: round(float(np.mean(vals)), 4)
                for col_name, vals in agg_all.items()
                if vals
            }

            return {
                "success": True,
                "output_dir": str(output_project_dir),
                "summary_json": str(summary_json_file),
                "summary_csv": str(summary_csv_file),
                "details_csv": str(details_csv_file),
                "evaluated_views": len(all_rows),
                "summary_means": summary_means,
                "elapsed_seconds": elapsed_now,
            }
        except InterruptedError:
            safe_cleanup_session(output_project_dir, input_dir=projection_dir)
            raise
