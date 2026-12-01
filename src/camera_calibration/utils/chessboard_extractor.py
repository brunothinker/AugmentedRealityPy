import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from src.formats import SUPPORTED_IMAGE_EXTENSIONS
from src.utils.progress import ProgressInfo

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ChessboardExtractionResult:
    """Resultado da detecção de quinas de tabuleiro em um conjunto de imagens."""

    object_points: list[np.ndarray]
    image_points: list[np.ndarray]
    image_size: tuple[int, int]  # (width, height)
    matched_filenames: list[str]
    total_images: int


def list_calibration_images(images_dir: Path) -> list[Path]:
    """Lista ordenadamente as imagens suportadas em um diretório."""
    if not images_dir.is_dir():
        raise FileNotFoundError(f"Diretório de imagens não encontrado: '{images_dir}'")
    return sorted(
        p
        for p in images_dir.iterdir()
        if p.is_file() and p.suffix.lower() in SUPPORTED_IMAGE_EXTENSIONS
    )


def extract_chessboard_corners(
    images_dir: Path,
    board_dimensions: tuple[int, int],
    square_size_mm: float,
    progress_callback: Callable[[ProgressInfo], None] | None = None,
    cancel_event: threading.Event | None = None,
    label_prefix: str = "",
) -> ChessboardExtractionResult:
    """Localiza quinas internas de tabuleiro xadrez com refinamento subpixel."""
    cols, rows = board_dimensions
    if cols < 2 or rows < 2:
        raise ValueError("As dimensões internas do tabuleiro devem ser >= 2x2.")
    if square_size_mm <= 0:
        raise ValueError("O tamanho do quadrado (mm) deve ser maior que zero.")

    image_paths = list_calibration_images(images_dir)
    if not image_paths:
        raise FileNotFoundError(f"Nenhuma imagem encontrada em '{images_dir}'.")

    criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 0.001)
    find_flags = (
        cv2.CALIB_CB_ADAPTIVE_THRESH
        | cv2.CALIB_CB_NORMALIZE_IMAGE
        | cv2.CALIB_CB_FAST_CHECK
    )

    obj_template = np.zeros((cols * rows, 3), np.float32)
    obj_template[:, :2] = np.mgrid[0:cols, 0:rows].T.reshape(-1, 2)
    obj_template *= float(square_size_mm)

    object_points: list[np.ndarray] = []
    image_points: list[np.ndarray] = []
    matched_filenames: list[str] = []
    image_size: tuple[int, int] | None = None

    total = len(image_paths)
    start_time = time.perf_counter()

    for idx, img_path in enumerate(image_paths, start=1):
        if cancel_event and cancel_event.is_set():
            raise InterruptedError("CANCELLED_BY_USER")

        frame = cv2.imread(str(img_path))
        if frame is not None:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            h, w = gray.shape[:2]
            if image_size is None:
                image_size = (w, h)
            elif (w, h) != image_size:
                logger.warning(
                    f"Ignorando '{img_path.name}': resolução ({w}x{h}) difere de {image_size}."
                )
                continue

            found, corners = cv2.findChessboardCorners(gray, (cols, rows), find_flags)
            if found and corners is not None:
                refined = cv2.cornerSubPix(gray, corners, (11, 11), (-1, -1), criteria)
                object_points.append(obj_template.copy())
                image_points.append(refined)
                matched_filenames.append(img_path.name)

        if progress_callback:
            elapsed = time.perf_counter() - start_time
            eta = (elapsed / idx) * (total - idx) if idx < total else 0.0
            item_label = (
                f"{label_prefix}{img_path.name}" if label_prefix else img_path.name
            )
            progress_callback(
                ProgressInfo(
                    current=idx,
                    total=total,
                    current_item=item_label,
                    elapsed_seconds=round(elapsed, 2),
                    eta_seconds=round(eta, 2),
                )
            )

    if image_size is None or len(object_points) < 3:
        raise RuntimeError(
            f"Quinas insuficientes detectadas em '{images_dir.name}' "
            f"({len(object_points)}/{total} imagens válidas; mínimo recomendado: 3)."
        )

    logger.info(
        f"Tabuleiro detectado em {len(object_points)}/{total} imagens de '{images_dir.name}'."
    )
    return ChessboardExtractionResult(
        object_points=object_points,
        image_points=image_points,
        image_size=image_size,
        matched_filenames=matched_filenames,
        total_images=total,
    )
