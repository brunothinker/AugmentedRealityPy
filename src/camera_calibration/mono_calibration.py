import logging
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from src.camera_calibration.utils.chessboard_extractor import extract_chessboard_corners
from src.utils.cleanup import safe_cleanup_session
from src.utils.execution_timer import track_execution
from src.utils.progress import ProgressInfo

logger = logging.getLogger(__name__)


def format_colmap_opencv_params(mtx: np.ndarray, dist: np.ndarray) -> str:
    """Formata intrínsecos e distorção no padrão OPENCV do COLMAP (fx,fy,cx,cy,k1,k2,p1,p2)."""
    fx, fy = float(mtx[0, 0]), float(mtx[1, 1])
    cx, cy = float(mtx[0, 2]), float(mtx[1, 2])
    d = dist.ravel()
    k1 = float(d[0]) if len(d) > 0 else 0.0
    k2 = float(d[1]) if len(d) > 1 else 0.0
    p1 = float(d[2]) if len(d) > 2 else 0.0
    p2 = float(d[3]) if len(d) > 3 else 0.0
    return f"{fx:.12f},{fy:.12f},{cx:.12f},{cy:.12f},{k1:.12f},{k2:.12f},{p1:.12f},{p2:.12f}"


def run_mono_calibration(
    input_dir: Path,
    output_project_dir: Path,
    board_dimensions: tuple[int, int],
    square_size_mm: float,
    progress_callback: Callable[[ProgressInfo], None] | None = None,
    cancel_event: threading.Event | None = None,
) -> dict[str, Any]:
    """Executa calibração intrínseca monocular e salva os parâmetros no formato COLMAP."""
    with track_execution(
        logger, f"Calibração Monocular ({output_project_dir.name})"
    ) as stats:
        try:
            extraction = extract_chessboard_corners(
                images_dir=input_dir,
                board_dimensions=board_dimensions,
                square_size_mm=square_size_mm,
                progress_callback=progress_callback,
                cancel_event=cancel_event,
            )

            if cancel_event and cancel_event.is_set():
                raise InterruptedError("CANCELLED_BY_USER")

            logger.info("Otimizando parâmetros intrínsecos (cv2.calibrateCamera)...")
            rms_error, mtx, dist, _, _ = cv2.calibrateCamera(
                extraction.object_points,
                extraction.image_points,
                extraction.image_size,
                None,
                None,
            )

            output_project_dir.mkdir(parents=True, exist_ok=True)
            params_str = format_colmap_opencv_params(mtx, dist)
            out_file = output_project_dir / f"{output_project_dir.name}.txt"
            out_file.write_text(params_str + "\n", encoding="utf-8")

            report_file = output_project_dir / f"{output_project_dir.name}_SUMMARY.txt"
            report_file.write_text(
                (
                    f"PROJETO: {output_project_dir.name}\n"
                    f"IMAGENS_VALIDAS: {len(extraction.matched_filenames)}/{extraction.total_images}\n"
                    f"RESOLUCAO: {extraction.image_size[0]}x{extraction.image_size[1]}\n"
                    f"RMS_REPROJECTION_ERROR_PX: {rms_error:.6f}\n"
                    f"COLMAP_OPENCV_PARAMS: {params_str}\n"
                ),
                encoding="utf-8",
            )

            logger.info(
                f"Calibração Monocular salva em '{out_file}' (RMS: {rms_error:.4f} px)."
            )
            return {
                "success": True,
                "output_dir": str(output_project_dir),
                "params_file": str(out_file),
                "colmap_params": params_str,
                "rms_error": float(rms_error),
                "valid_images": len(extraction.matched_filenames),
                "elapsed_seconds": stats.elapsed_seconds,
            }
        except InterruptedError:
            safe_cleanup_session(output_project_dir, input_dir=input_dir)
            raise
