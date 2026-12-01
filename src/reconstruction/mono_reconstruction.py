import logging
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


def run_mono_reconstruction(
    frames_dir: Path,
    output_project_dir: Path,
    config_path: Path | None = None,
    camera_params: str | None = None,
    colmap_executable: str = "colmap",
    progress_callback: Callable[[float | None, str], None] | None = None,
    cancel_event: threading.Event | None = None,
) -> dict[str, Any]:
    """Executa o pipeline completo de reconstrução 3D monocular via COLMAP em 7 etapas.

    Args:
        frames_dir: Diretório contendo as imagens de entrada.
        output_project_dir: Diretório raiz onde o projeto COLMAP será gerado.
        config_path: Caminho opcional de um arquivo YAML de configuração.
        camera_params: Parâmetros intrínsecos fixos no formato OPENCV, se disponíveis.
        colmap_executable: Nome ou caminho do executável COLMAP.
        progress_callback: Função opcional para reportar progresso à interface.
        cancel_event: Evento de threading sinalizando interrupção pelo usuário.

    Returns:
        Dicionário com status da execução, diretório de saída e métricas de tempo.

    Raises:
        FileNotFoundError: Se frames_dir não existir.
        RuntimeError: Se o modelo esparso não for gerado na etapa de mapper.
    """
    if not frames_dir.is_dir():
        raise FileNotFoundError(f"Diretório de frames não encontrado: '{frames_dir}'")

    output_project_dir.mkdir(parents=True, exist_ok=True)
    cfg = load_colmap_yaml_config(output_project_dir, config_path=config_path)

    db_path = output_project_dir / "database.db"
    sparse_dir = output_project_dir / "sparse"
    dense_dir = output_project_dir / "dense"
    sparse_dir.mkdir(exist_ok=True)
    dense_dir.mkdir(exist_ok=True)

    feat_opts = {
        **cfg.get("feature_extractor", {}),
        "database_path": db_path,
        "image_path": frames_dir,
    }
    if camera_params:
        feat_opts["ImageReader.camera_model"] = "OPENCV"
        feat_opts["ImageReader.single_camera"] = True
        feat_opts["ImageReader.camera_params"] = camera_params

    cli = ColmapCommandBuilder(colmap_executable=colmap_executable)

    def _verify_sparse() -> None:
        if not (sparse_dir / "0").exists():
            raise RuntimeError(
                "Modelo esparso não gerado. Verifique a sobreposição ou calibração das imagens."
            )

    steps = [
        PipelineStep(
            "Extração de Features",
            cli.build("feature_extractor", feat_opts),
        ),
        PipelineStep(
            "Matcher Sequencial",
            cli.build(
                "sequential_matcher",
                {**cfg.get("sequential_matcher", {}), "database_path": db_path},
            ),
        ),
        PipelineStep(
            "Reconstrução Esparsa",
            cli.build(
                "mapper",
                {
                    **cfg.get("mapper", {}),
                    "database_path": db_path,
                    "image_path": frames_dir,
                    "output_path": sparse_dir,
                },
            ),
            post_check=_verify_sparse,
        ),
        PipelineStep(
            "Retificação de Imagens",
            cli.build(
                "image_undistorter",
                {
                    **cfg.get("image_undistorter", {}),
                    "image_path": frames_dir,
                    "input_path": sparse_dir / "0",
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

    return run_reconstruction_pipeline(
        pipeline_name=f"Reconstrução Monocular ({output_project_dir.name})",
        steps=steps,
        project_dir=output_project_dir,
        progress_callback=progress_callback,
        cancel_event=cancel_event,
        cleanup_fn=remove_intermediate_stereo_files,
    )
