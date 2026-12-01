import logging
import os
import tempfile
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import cv2

from src.acquisition.utils.video_probe import probe_video
from src.utils.cleanup import safe_cleanup_session
from src.utils.execution_timer import track_execution
from src.utils.progress import ProgressInfo

logger = logging.getLogger(__name__)


def _atomic_write_image(target_path: Path, image: Any, jpeg_quality: int = 95) -> None:
    """Grava uma imagem em disco de forma atômica via arquivo temporário.

    Args:
        target_path: Caminho final onde a imagem deve ser salva.
        image: Matriz NumPy contendo os pixels da imagem.
        jpeg_quality: Qualidade de compressão (0 a 100) aplicada a arquivos JPEG.

    Raises:
        OSError: Se o OpenCV falhar ao codificar ou gravar o arquivo.
    """
    target_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        dir=target_path.parent,
        prefix=f".{target_path.stem}_tmp_",
        suffix=target_path.suffix,
        delete=False,
    ) as tmp:
        tmp_path = Path(tmp.name)

    try:
        params = (
            [cv2.IMWRITE_JPEG_QUALITY, jpeg_quality]
            if target_path.suffix.lower() in {".jpg", ".jpeg"}
            else []
        )
        if not cv2.imwrite(str(tmp_path), image, params):
            raise OSError(f"cv2.imwrite falhou ao salvar '{target_path.name}'")
        os.replace(tmp_path, target_path)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise


def extract_frames_from_video(
    video_path: Path,
    output_dir: Path,
    fps_target: float | None = None,
    frame_step: int | None = None,
    image_ext: str = ".jpg",
    prefix: str = "frame",
    progress_callback: Callable[[ProgressInfo], None] | None = None,
    cancel_event: threading.Event | None = None,
) -> dict[str, Any]:
    """Extrai frames de um vídeo por taxa de FPS desejada ou passo fixo de quadros.

    Args:
        video_path: Caminho do arquivo de vídeo de entrada.
        output_dir: Diretório onde os frames extraídos serão salvos.
        fps_target: Taxa de amostragem desejada em frames por segundo.
        frame_step: Intervalo fixo entre frames capturados (tem prioridade sobre fps_target).
        image_ext: Extensão dos arquivos de saída (ex.: '.jpg', '.png').
        prefix: Prefixo utilizado na nomeação sequencial dos frames.
        progress_callback: Função opcional chamada periodicamente com o progresso.
        cancel_event: Evento de threading sinalizando interrupção pelo usuário.

    Returns:
        Dicionário com status de sucesso, diretório de saída, contagem de frames e tempo gasto.

    Raises:
        RuntimeError: Se o arquivo de vídeo não puder ser aberto para leitura.
        InterruptedError: Se a execução for cancelada via cancel_event.
    """
    meta = probe_video(video_path)
    output_dir.mkdir(parents=True, exist_ok=True)

    if frame_step is not None and frame_step >= 1:
        step = frame_step
    elif fps_target is not None and fps_target > 0:
        step = max(1, round(meta.fps / fps_target))
    else:
        step = 1

    ext = image_ext if image_ext.startswith(".") else f".{image_ext}"
    saved_count = 0
    frame_idx = 0

    with track_execution(logger, f"Extração de frames ({video_path.name})") as stats:
        cap = cv2.VideoCapture(str(video_path))
        if not cap.isOpened():
            raise RuntimeError(f"Falha ao abrir vídeo para leitura: '{video_path}'")

        start_time = time.perf_counter()
        try:
            while True:
                if cancel_event and cancel_event.is_set():
                    raise InterruptedError("CANCELLED_BY_USER")

                ret, frame = cap.read()
                if not ret:
                    break

                if frame_idx % step == 0:
                    saved_count += 1
                    filename = f"{prefix}_{saved_count:06d}{ext}"
                    _atomic_write_image(output_dir / filename, frame)

                frame_idx += 1
                if progress_callback and meta.total_frames > 0 and frame_idx % 10 == 0:
                    elapsed = time.perf_counter() - start_time
                    eta = (elapsed / frame_idx) * (meta.total_frames - frame_idx)
                    progress_callback(
                        ProgressInfo(
                            current=min(frame_idx, meta.total_frames),
                            total=meta.total_frames,
                            current_item=f"{prefix}_{saved_count:06d}{ext}",
                            elapsed_seconds=round(elapsed, 2),
                            eta_seconds=round(eta, 2),
                        )
                    )
        except InterruptedError:
            safe_cleanup_session(output_dir)
            raise
        finally:
            cap.release()

    logger.info(
        f"Frames extraídos: {saved_count} de {frame_idx} lidos (passo={step}, FPS original={meta.fps:.2f})."
    )
    return {
        "success": saved_count > 0,
        "output_dir": str(output_dir),
        "saved_frames": saved_count,
        "total_read": frame_idx,
        "step": step,
        "elapsed_seconds": stats.elapsed_seconds,
    }
