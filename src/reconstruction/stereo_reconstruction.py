import json
import logging
import shutil
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from src.reconstruction.utils.colmap_cli_builder import ColmapCommandBuilder
from src.reconstruction.utils.pipeline_runner import (
    PipelineStep,
    load_colmap_yaml_config,
    run_reconstruction_pipeline,
)
from src.utils.cleanup import remove_intermediate_stereo_files

logger = logging.getLogger(__name__)


def _prepare_stereo_workspace(
    left_dir: Path, right_dir: Path, merged_images_dir: Path
) -> None:
    """Copia os pares esquerda/direita preservando os nomes originais dos arquivos."""
    out_left = merged_images_dir / "esquerda"
    out_right = merged_images_dir / "direita"
    out_left.mkdir(parents=True, exist_ok=True)
    out_right.mkdir(parents=True, exist_ok=True)

    left_files = sorted(p for p in left_dir.iterdir() if p.is_file())
    right_files = sorted(p for p in right_dir.iterdir() if p.is_file())
    if not left_files or len(left_files) != len(right_files):
        raise ValueError(
            f"As pastas esquerda ({len(left_files)}) e direita ({len(right_files)}) devem ter a mesma quantidade não-nula de imagens."
        )

    for src_l, src_r in zip(left_files, right_files, strict=True):
        shutil.copy2(src_l, out_left / src_l.name)
        shutil.copy2(src_r, out_right / src_r.name)


def _generate_stereo_rig_json(output_project_dir: Path, baseline_meters: float) -> Path:
    """Gera o rig_config.json na raiz do projeto (direita como sensor de referência)."""
    output_project_dir.mkdir(parents=True, exist_ok=True)
    rig_file = output_project_dir / "rig_config.json"

    rig_data = [
        {
            "cameras": [
                {
                    "image_prefix": "direita/",
                    "ref_sensor": True,
                },
                {
                    "image_prefix": "esquerda/",
                    "cam_from_rig_translation": [float(baseline_meters), 0.0, 0.0],
                    "cam_from_rig_rotation": [1.0, 0.0, 0.0, 0.0],
                },
            ]
        }
    ]
    rig_file.write_text(json.dumps(rig_data, indent=4), encoding="utf-8")
    return rig_file


def run_stereo_reconstruction(
    left_dir: Path,
    right_dir: Path,
    output_project_dir: Path,
    baseline_meters: float | None = None,
    config_path: Path | None = None,
    rig_config_path: Path | None = None,
    colmap_executable: str = "colmap",
    progress_callback: Callable[[float | None, str], None] | None = None,
    cancel_event: threading.Event | None = None,
) -> dict[str, Any]:
    """Executa o pipeline completo de reconstrução 3D estéreo com ajuste de rig via COLMAP."""
    if not left_dir.is_dir() or not right_dir.is_dir():
        raise FileNotFoundError(
            "Diretórios esquerdo e direito são obrigatórios para reconstrução estéreo."
        )

    output_project_dir.mkdir(parents=True, exist_ok=True)
    cfg = load_colmap_yaml_config(output_project_dir, config_path=config_path)

    merged_images_dir = output_project_dir / "images"
    _prepare_stereo_workspace(left_dir, right_dir, merged_images_dir)

    db_path = output_project_dir / "database.db"
    sparse_dir = output_project_dir / "sparse"
    sparse_rigged_init = sparse_dir / "0_rigged"
    sparse_rig_final = sparse_dir / "rig"
    dense_dir = output_project_dir / "dense"

    sparse_dir.mkdir(exist_ok=True)
    sparse_rigged_init.mkdir(exist_ok=True)
    sparse_rig_final.mkdir(exist_ok=True)
    dense_dir.mkdir(exist_ok=True)

    cli = ColmapCommandBuilder(colmap_executable=colmap_executable)

    def _verify_sparse() -> None:
        if not (sparse_dir / "0").exists():
            raise RuntimeError("Falha no Mapper: Câmeras não conectaram.")

    def _verify_rig_final() -> None:
        if not (sparse_rig_final / "cameras.bin").exists():
            raise RuntimeError("Falha na otimização do Rig: Modelo final não gerado.")

    steps: list[PipelineStep] = [
        PipelineStep(
            "Extração de Features (Estéreo)",
            cli.build(
                "feature_extractor",
                {
                    **cfg.get("feature_extractor", {}),
                    "database_path": db_path,
                    "image_path": merged_images_dir,
                    "ImageReader.single_camera_per_folder": True,
                    "ImageReader.camera_model": "OPENCV",
                },
            ),
        ),
        PipelineStep(
            "Matcher Sequencial",
            cli.build(
                "sequential_matcher",
                {**cfg.get("sequential_matcher", {}), "database_path": db_path},
            ),
        ),
        PipelineStep(
            "Reconstrução Esparsa (Inicial)",
            cli.build(
                "mapper",
                {
                    **cfg.get("mapper", {}),
                    "database_path": db_path,
                    "image_path": merged_images_dir,
                    "output_path": sparse_dir,
                },
            ),
            post_check=_verify_sparse,
        ),
    ]

    effective_rig_path: Path | None = None
    if rig_config_path is not None and Path(rig_config_path).is_file():
        effective_rig_path = Path(rig_config_path)
    elif baseline_meters is not None and baseline_meters > 0:
        effective_rig_path = _generate_stereo_rig_json(
            output_project_dir, baseline_meters
        )

    active_sparse = sparse_dir / "0"
    if effective_rig_path is not None:
        steps.extend(
            [
                PipelineStep(
                    "Configuração do Rig",
                    cli.build(
                        "rig_configurator",
                        {
                            "database_path": db_path,
                            "input_path": sparse_dir / "0",
                            "rig_config_path": effective_rig_path,
                            "output_path": sparse_rigged_init,
                        },
                    ),
                ),
                PipelineStep(
                    "Ajuste de Bundle (Escala Real)",
                    cli.build(
                        "bundle_adjuster",
                        {
                            **cfg.get("bundle_adjuster", {}),
                            "input_path": sparse_rigged_init,
                            "output_path": sparse_rig_final,
                            "BundleAdjustment.refine_rig_from_world": False,
                            "BundleAdjustment.refine_sensor_from_rig": False,
                        },
                    ),
                    post_check=_verify_rig_final,
                ),
            ]
        )
        active_sparse = sparse_rig_final

    steps.extend(
        [
            PipelineStep(
                "Retificação de Imagens",
                cli.build(
                    "image_undistorter",
                    {
                        **cfg.get("image_undistorter", {}),
                        "image_path": merged_images_dir,
                        "input_path": active_sparse,
                        "output_path": dense_dir,
                        "output_type": "COLMAP",
                    },
                ),
            ),
            PipelineStep(
                "Estéreo Patch Match",
                cli.build(
                    "patch_match_stereo",
                    {**cfg.get("patch_match_stereo", {}), "workspace_path": dense_dir},
                ),
            ),
            PipelineStep(
                "Fusão (Point Cloud)",
                cli.build(
                    "stereo_fusion",
                    {
                        **cfg.get("stereo_fusion", {}),
                        "workspace_path": dense_dir,
                        "output_path": dense_dir / "modelo_fusionado.ply",
                    },
                ),
            ),
            PipelineStep(
                "Geração de Malha (Poisson)",
                cli.build(
                    "poisson_mesher",
                    {
                        **cfg.get("poisson_mesher", {}),
                        "input_path": dense_dir / "modelo_fusionado.ply",
                        "output_path": dense_dir / "malha_final.ply",
                    },
                ),
            ),
        ]
    )

    return run_reconstruction_pipeline(
        pipeline_name=f"Reconstrução Estéreo ({output_project_dir.name})",
        steps=steps,
        project_dir=output_project_dir,
        progress_callback=progress_callback,
        cancel_event=cancel_event,
        cleanup_fn=remove_intermediate_stereo_files,
    )
