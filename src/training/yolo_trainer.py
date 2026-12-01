"""Módulo genérico de treinamento de detectores YOLOv8/YOLO11 para objetos customizados.

Suporta datasets já estruturados com ``data.yaml`` (incluindo o dataset padrão
``resources/datasets/caixa``) ou pastas brutas contendo imagens e anotações ``.txt``
no formato YOLO, realizando divisão automática treino/validação, acompanhamento
de progresso por época e ativação opcional dos pesos treinados no módulo de métricas.
"""

import logging
import random
import shutil
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import yaml

from src.formats import SUPPORTED_IMAGE_EXTENSIONS
from src.metrics.evaluator import resolve_default_yolo_weights
from src.utils.cleanup import safe_cleanup_session
from src.utils.execution_timer import track_execution
from src.utils.progress import ProgressInfo

logger = logging.getLogger(__name__)


def _find_project_root() -> Path:
    """Localiza a raiz do repositório buscando pelo diretório ``resources/`` ou ``main.py``."""
    current = Path(__file__).resolve().parent
    for parent in (current, *current.parents):
        if (parent / "resources").is_dir() or (parent / "main.py").is_file():
            return parent
    return Path(__file__).resolve().parents[2]


def resolve_default_dataset_dir() -> Path:
    """Retorna o caminho do dataset padrão de referência (``resources/datasets/caixa``)."""
    return _find_project_root() / "resources" / "datasets" / "caixa"


def resolve_default_training_runs_dir() -> Path:
    """Retorna o diretório padrão interno onde os treinos YOLO são armazenados."""
    return _find_project_root() / "resources" / "training_runs"


def _infer_class_names(dataset_dir: Path, label_files: list[Path]) -> dict[int, str]:
    """Lê nomes de classes de ``classes.txt``/``notes.json`` ou infere IDs numéricos."""
    classes_txt = dataset_dir / "classes.txt"
    if not classes_txt.is_file() and (dataset_dir / "labels" / "classes.txt").is_file():
        classes_txt = dataset_dir / "labels" / "classes.txt"

    if classes_txt.is_file():
        lines = [
            ln.strip()
            for ln in classes_txt.read_text(encoding="utf-8").splitlines()
            if ln.strip()
        ]
        if lines:
            return {idx: name for idx, name in enumerate(lines)}

    class_ids: set[int] = set()
    for lbl in label_files:
        for line in lbl.read_text(encoding="utf-8", errors="ignore").splitlines():
            parts = line.strip().split()
            if parts and parts[0].isdigit():
                class_ids.add(int(parts[0]))

    if not class_ids:
        return {0: dataset_dir.name or "objeto"}
    return {
        cid: (dataset_dir.name if len(class_ids) == 1 and cid == 0 else f"classe_{cid}")
        for cid in sorted(class_ids)
    }


def prepare_yolo_dataset(
    dataset_dir: Path,
    workspace_dir: Path,
    val_ratio: float = 0.2,
    seed: int = 42,
) -> Path:
    """Prepara um ``data.yaml`` válido e portátil para treinamento YOLO.

    Se ``dataset_dir`` já contiver ``data.yaml``, copia o YAML resolvendo ``path``
    para o caminho absoluto real de ``dataset_dir`` (evitando problemas de diretório
    corrente). Caso contrário, coleta pares imagem + ``.txt``, divide em ``train``
    e ``val`` dentro de ``workspace_dir/dataset`` e gera um novo ``data.yaml``.

    Args:
        dataset_dir: Pasta contendo o dataset anotado.
        workspace_dir: Diretório do projeto de treinamento onde arquivos auxiliares ficam.
        val_ratio: Fração destinada à validação quando o split automático for necessário.
        seed: Semente aleatória para reprodutibilidade do split treino/validação.

    Returns:
        Caminho do arquivo ``data.yaml`` pronto para ser passado ao ``YOLO.train()``.

    Raises:
        FileNotFoundError: Se ``dataset_dir`` não existir.
        ValueError: Se nenhuma imagem com anotação ``.txt`` correspondente for encontrada.
    """
    if not dataset_dir.is_dir():
        raise FileNotFoundError(f"Pasta de dataset não encontrada: '{dataset_dir}'")

    workspace_dir.mkdir(parents=True, exist_ok=True)
    existing_yaml = dataset_dir / "data.yaml"
    if not existing_yaml.is_file():
        existing_yaml = dataset_dir / "dataset.yaml"

    if existing_yaml.is_file():
        cfg = yaml.safe_load(existing_yaml.read_text(encoding="utf-8")) or {}
        cfg["path"] = str(dataset_dir.resolve())
        cfg.setdefault("train", "images/train")
        cfg.setdefault("val", "images/val")
        resolved_yaml = workspace_dir / "resolved_data.yaml"
        resolved_yaml.write_text(
            yaml.safe_dump(cfg, sort_keys=False, allow_unicode=True),
            encoding="utf-8",
        )
        return resolved_yaml

    images = sorted(
        p
        for p in dataset_dir.rglob("*")
        if p.is_file() and p.suffix.lower() in SUPPORTED_IMAGE_EXTENSIONS
    )
    labels_by_stem: dict[str, Path] = {
        p.stem: p
        for p in dataset_dir.rglob("*.txt")
        if p.is_file() and p.name != "classes.txt"
    }

    paired: list[tuple[Path, Path]] = [
        (img, labels_by_stem[img.stem])
        for img in images
        if img.stem in labels_by_stem
    ]
    if not paired:
        raise ValueError(
            f"Nenhum par (imagem + arquivo .txt YOLO) encontrado em '{dataset_dir}'."
        )

    rng = random.Random(seed)
    shuffled = list(paired)
    rng.shuffle(shuffled)

    n_val = max(1, round(len(shuffled) * val_ratio)) if len(shuffled) >= 2 else 0
    val_pairs = shuffled[:n_val]
    train_pairs = shuffled[n_val:] if n_val < len(shuffled) else shuffled

    prepared_root = workspace_dir / "prepared_dataset"
    for split_name, pairs in (("train", train_pairs), ("val", val_pairs or train_pairs)):
        img_out = prepared_root / "images" / split_name
        lbl_out = prepared_root / "labels" / split_name
        img_out.mkdir(parents=True, exist_ok=True)
        lbl_out.mkdir(parents=True, exist_ok=True)
        for img_p, lbl_p in pairs:
            shutil.copy2(img_p, img_out / img_p.name)
            shutil.copy2(lbl_p, lbl_out / lbl_p.name)

    names_map = _infer_class_names(dataset_dir, [lbl for _, lbl in paired])
    yaml_payload = {
        "path": str(prepared_root.resolve()),
        "train": "images/train",
        "val": "images/val",
        "names": names_map,
    }
    generated_yaml = prepared_root / "data.yaml"
    generated_yaml.write_text(
        yaml.safe_dump(yaml_payload, sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )
    return generated_yaml


def run_yolo_training(
    dataset_dir: Path,
    output_project_dir: Path | None = None,
    project_name: str = "treino_yolo",
    base_model: str = "yolov8n.pt",
    epochs: int = 50,
    imgsz: int = 640,
    batch: int = 16,
    activate_in_metrics: bool = True,
    progress_callback: Callable[[ProgressInfo], None] | None = None,
    cancel_event: threading.Event | None = None,
) -> dict[str, Any]:
    """Treina um modelo detector YOLO e salva os pesos resultantes no projeto interno.

    Args:
        dataset_dir: Diretório do dataset (com ``data.yaml`` ou pastas ``images/`` e ``labels/``).
        output_project_dir: Diretório opcional de destino; se omitido, usa
            ``resources/training_runs/<project_name>``.
        project_name: Nome do experimento utilizado quando ``output_project_dir`` não é informado.
        base_model: Nome ou caminho do checkpoint pré-treinado (ex.: ``"yolov8n.pt"``).
        epochs: Número de épocas de treinamento.
        imgsz: Resolução quadrada de entrada para treino (ex.: ``640``).
        batch: Tamanho do lote (batch size).
        activate_in_metrics: Se True, copia o ``best.pt`` gerado para
            ``resources/models/yolo_best.pt`` para uso imediato nas métricas.
        progress_callback: Função opcional chamada ao final de cada época com ProgressInfo.
        cancel_event: Evento de threading monitorado para interromper o treino.

    Returns:
        Dicionário com ``success``, ``output_dir``, ``best_weights``, ``activated_weights``,
        ``epochs`` e ``elapsed_seconds``.
    """
    if epochs < 1:
        raise ValueError("O número de épocas deve ser >= 1.")
    if imgsz < 32:
        raise ValueError("O tamanho de imagem (imgsz) deve ser >= 32.")
    if batch < 1:
        raise ValueError("O batch size deve ser >= 1.")

    resolved_out_dir = (
        Path(output_project_dir)
        if output_project_dir is not None
        else resolve_default_training_runs_dir() / project_name
    )

    with track_execution(
        logger, f"Treinamento YOLO ({resolved_out_dir.name})"
    ) as stats:
        try:
            data_yaml = prepare_yolo_dataset(
                dataset_dir=dataset_dir,
                workspace_dir=resolved_out_dir,
            )
            logger.info(f"Dataset preparado em '{data_yaml}'. Carregando '{base_model}'...")

            from ultralytics.models.yolo import YOLO

            model = YOLO(base_model)
            start_time = time.perf_counter()

            def _on_fit_epoch_end(trainer: Any) -> None:
                if cancel_event and cancel_event.is_set():
                    trainer.stop = True
                    return
                current_epoch = int(getattr(trainer, "epoch", 0)) + 1
                total_epochs = int(getattr(trainer, "epochs", epochs))
                elapsed = time.perf_counter() - start_time
                eta = (
                    (elapsed / current_epoch) * (total_epochs - current_epoch)
                    if current_epoch < total_epochs
                    else 0.0
                )
                if progress_callback:
                    progress_callback(
                        ProgressInfo(
                            current=min(current_epoch, total_epochs),
                            total=total_epochs,
                            current_item=f"Época {current_epoch}/{total_epochs}",
                            elapsed_seconds=round(elapsed, 2),
                            eta_seconds=round(eta, 2),
                        )
                    )

            model.add_callback("on_fit_epoch_end", _on_fit_epoch_end)

            run_name = "yolo_run"
            model.train(
                data=str(data_yaml),
                epochs=epochs,
                imgsz=imgsz,
                batch=batch,
                project=str(resolved_out_dir.resolve()),
                name=run_name,
                exist_ok=True,
                verbose=False,
            )

            if cancel_event and cancel_event.is_set():
                raise InterruptedError("CANCELLED_BY_USER")

            run_dir = resolved_out_dir / run_name
            raw_best = run_dir / "weights" / "best.pt"
            exported_best = resolved_out_dir / "yolo_best.pt"
            if raw_best.is_file():
                shutil.copy2(raw_best, exported_best)

            activated_path: str | None = None
            if activate_in_metrics and exported_best.is_file():
                target_active = resolve_default_yolo_weights()
                target_active.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(exported_best, target_active)
                activated_path = str(target_active)
                logger.info(
                    f"Pesos treinados ativados para o módulo de Métricas em '{target_active}'."
                )

            return {
                "success": exported_best.is_file(),
                "output_dir": str(resolved_out_dir),
                "best_weights": str(exported_best),
                "activated_weights": activated_path,
                "epochs": epochs,
                "elapsed_seconds": stats.elapsed_seconds,
            }
        except InterruptedError:
            safe_cleanup_session(resolved_out_dir, input_dir=dataset_dir)
            raise
