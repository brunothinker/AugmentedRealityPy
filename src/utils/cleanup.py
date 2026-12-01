import logging
import shutil
from pathlib import Path

logger = logging.getLogger(__name__)


def safe_cleanup_session(session_dir: Path, input_dir: Path | None = None) -> None:
    """Remove o diretório parcial de uma sessão cancelada, protegendo a pasta de entrada."""
    if not session_dir.exists():
        return
    if input_dir is not None and session_dir.resolve() == input_dir.resolve():
        logger.error(
            "Abortando limpeza: diretório de sessão coincide com diretório de entrada."
        )
        return
    shutil.rmtree(session_dir, ignore_errors=True)
    logger.info(f"Diretório parcial removido: '{session_dir}'")


def remove_intermediate_stereo_files(project_dir: Path) -> None:
    """Remove a subpasta intermediária pesada dense/stereo gerada pelo COLMAP."""
    stereo_dir = project_dir / "dense" / "stereo"
    if stereo_dir.exists() and stereo_dir.is_dir():
        try:
            shutil.rmtree(stereo_dir)
            logger.info("Limpeza concluída: Subpasta 'dense/stereo' removida com sucesso.")
        except Exception as exc:  # noqa: BLE001
            logger.warning(f"Falha ao remover arquivos temporários de 'dense/stereo': {exc}")
