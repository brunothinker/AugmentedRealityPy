import logging
import shutil
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from src.reconstruction.utils.colmap_process_runner import run_colmap_command
from src.utils.execution_timer import format_duration, track_execution

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PipelineStep:
    """Representa uma etapa atômica de um pipeline de reconstrução COLMAP."""

    name: str
    command: list[str]
    post_check: Callable[[], None] | None = None


def _find_project_root() -> Path:
    """Localiza a raiz do repositório buscando pelo arquivo main.py ou diretório resources/."""
    current = Path(__file__).resolve().parent
    for parent in (current, *current.parents):
        if (parent / "resources" / "colmap_config.yaml").is_file() or (
            parent / "main.py"
        ).is_file():
            return parent
    return Path(__file__).resolve().parents[3]


def resolve_default_config_path() -> Path:
    """Retorna o caminho padrão de configuração COLMAP em resources/colmap_config.yaml."""
    return _find_project_root() / "resources" / "colmap_config.yaml"


def _attach_project_file_logger(
    project_dir: Path,
) -> tuple[logging.Logger, logging.FileHandler]:
    """Anexa um FileHandler dedicado em DEBUG ao logger 'src' para salvar fluxo_reconstrucao.log."""
    project_dir.mkdir(parents=True, exist_ok=True)
    log_path = project_dir / "fluxo_reconstrucao.log"

    file_handler = logging.FileHandler(log_path, mode="a", encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(
        logging.Formatter("%(asctime)s - %(levelname)s - %(message)s")
    )

    src_logger = logging.getLogger("src")
    if src_logger.level == logging.NOTSET or src_logger.level > logging.DEBUG:
        src_logger.setLevel(logging.DEBUG)
    src_logger.addHandler(file_handler)
    return src_logger, file_handler


def copy_and_load_colmap_yaml(
    output_project_dir: Path,
    config_path: Path | None = None,
) -> tuple[dict[str, Any], Path]:
    """Copia o arquivo YAML selecionado para a pasta configs/ do projeto e carrega seus parâmetros."""
    source_yaml = (
        Path(config_path) if config_path is not None else resolve_default_config_path()
    )

    if not source_yaml.is_file():
        raise FileNotFoundError(
            f"Arquivo de configuração YAML não encontrado: '{source_yaml}'"
        )

    configs_dir = output_project_dir / "configs"
    configs_dir.mkdir(parents=True, exist_ok=True)
    copied_yaml = configs_dir / source_yaml.name
    if source_yaml.resolve() != copied_yaml.resolve():
        shutil.copy2(source_yaml, copied_yaml)

    logger.info(
        f"Configuração COLMAP '{source_yaml.name}' carregada de '{source_yaml}' e salva em '{copied_yaml}'."
    )
    with open(copied_yaml, encoding="utf-8") as f:
        return (yaml.safe_load(f) or {}), copied_yaml


def load_colmap_yaml_config(
    output_project_dir: Path,
    config_path: Path | None = None,
) -> dict[str, Any]:
    """Carrega os parâmetros YAML de reconstrução e salva uma cópia no projeto de destino."""
    cfg, _ = copy_and_load_colmap_yaml(
        output_project_dir=output_project_dir,
        config_path=config_path,
    )
    return cfg


def run_reconstruction_pipeline(
    pipeline_name: str,
    steps: list[PipelineStep],
    project_dir: Path,
    progress_callback: Callable[[float | None, str], None] | None = None,
    cancel_event: threading.Event | None = None,
    cleanup_fn: Callable[[Path], None] | None = None,
) -> dict[str, Any]:
    """Executa sequencialmente as etapas de um pipeline COLMAP medindo tempos e gravando log em disco."""
    total_steps = len(steps)
    step_timings: dict[str, float] = {}
    src_logger, file_handler = _attach_project_file_logger(project_dir)

    try:
        with track_execution(logger, pipeline_name) as total_stats:
            for idx, step in enumerate(steps, start=1):
                if cancel_event and cancel_event.is_set():
                    raise InterruptedError("CANCELLED_BY_USER")

                step_label = f"Etapa {idx}/{total_steps}: {step.name}"
                logger.info(f"Iniciando {step_label}")
                logger.debug(f"Comando CLI: {' '.join(step.command)}")

                if progress_callback:
                    progress_callback((idx - 1) / total_steps, step_label)

                step_start = time.perf_counter()
                run_colmap_command(
                    command=step.command,
                    status_prefix=step_label,
                    progress_callback=progress_callback,
                    cancel_event=cancel_event,
                )
                step_elapsed = round(time.perf_counter() - step_start, 2)
                step_timings[step.name] = step_elapsed
                logger.info(
                    f"[TIMER] '{step.name}' concluída em {format_duration(step_elapsed)}."
                )

                if step.post_check:
                    step.post_check()

            if cleanup_fn:
                cleanup_fn(project_dir)

            if progress_callback:
                progress_callback(1.0, f"{pipeline_name} finalizado com sucesso!")

        return {
            "success": True,
            "output_dir": str(project_dir),
            "elapsed_seconds": total_stats.elapsed_seconds,
            "step_timings": step_timings,
        }
    finally:
        src_logger.removeHandler(file_handler)
        file_handler.close()
