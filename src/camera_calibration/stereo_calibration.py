import json
import logging
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from src.camera_calibration.mono_calibration import format_colmap_opencv_params
from src.camera_calibration.utils.chessboard_extractor import extract_chessboard_corners
from src.utils.cleanup import safe_cleanup_session
from src.utils.execution_timer import track_execution
from src.utils.progress import ProgressInfo

logger = logging.getLogger(__name__)


def _rotation_matrix_to_quaternion(rot: np.ndarray) -> list[float]:
    """Converte matriz de rotação 3x3 para quatérnio [qw, qx, qy, qz] (padrão COLMAP)."""
    trace = float(np.trace(rot))
    if trace > 0.0:
        s = 0.5 / np.sqrt(trace + 1.0)
        qw = 0.25 / s
        qx = (rot[2, 1] - rot[1, 2]) * s
        qy = (rot[0, 2] - rot[2, 0]) * s
        qz = (rot[1, 0] - rot[0, 1]) * s
    elif rot[0, 0] > rot[1, 1] and rot[0, 0] > rot[2, 2]:
        s = 2.0 * np.sqrt(1.0 + rot[0, 0] - rot[1, 1] - rot[2, 2])
        qw = (rot[2, 1] - rot[1, 2]) / s
        qx = 0.25 * s
        qy = (rot[0, 1] + rot[1, 0]) / s
        qz = (rot[0, 2] + rot[2, 0]) / s
    elif rot[1, 1] > rot[2, 2]:
        s = 2.0 * np.sqrt(1.0 + rot[1, 1] - rot[0, 0] - rot[2, 2])
        qw = (rot[0, 2] - rot[2, 0]) / s
        qx = (rot[0, 1] + rot[1, 0]) / s
        qy = 0.25 * s
        qz = (rot[1, 2] + rot[2, 1]) / s
    else:
        s = 2.0 * np.sqrt(1.0 + rot[2, 2] - rot[0, 0] - rot[1, 1])
        qw = (rot[1, 0] - rot[0, 1]) / s
        qx = (rot[0, 2] + rot[2, 0]) / s
        qy = (rot[1, 2] + rot[2, 1]) / s
        qz = 0.25 * s
    quat = np.array([qw, qx, qy, qz], dtype=np.float64)
    quat /= np.linalg.norm(quat)
    return [float(v) for v in quat]


def run_stereo_calibration(
    left_dir: Path,
    right_dir: Path,
    output_project_dir: Path,
    board_dimensions: tuple[int, int],
    square_size_mm: float,
    progress_callback: Callable[[ProgressInfo], None] | None = None,
    cancel_event: threading.Event | None = None,
) -> dict[str, Any]:
    """Executa calibração estéreo (Esquerda e Direita) e exporta intrínsecos, extrínsecos e rig_config.json."""
    with track_execution(
        logger, f"Calibração Estéreo ({output_project_dir.name})"
    ) as stats:
        try:

            def _scaled_progress(phase: int) -> Callable[[ProgressInfo], None] | None:
                if progress_callback is None:
                    return None

                def _cb(info: ProgressInfo) -> None:
                    combined_total = info.total * 2
                    combined_current = (phase * info.total) + info.current
                    progress_callback(
                        ProgressInfo(
                            current=combined_current,
                            total=combined_total,
                            current_item=info.current_item,
                            elapsed_seconds=info.elapsed_seconds,
                            eta_seconds=info.eta_seconds,
                        )
                    )

                return _cb

            ext_left = extract_chessboard_corners(
                images_dir=left_dir,
                board_dimensions=board_dimensions,
                square_size_mm=square_size_mm,
                progress_callback=_scaled_progress(0),
                cancel_event=cancel_event,
                label_prefix="[Esq] ",
            )
            ext_right = extract_chessboard_corners(
                images_dir=right_dir,
                board_dimensions=board_dimensions,
                square_size_mm=square_size_mm,
                progress_callback=_scaled_progress(1),
                cancel_event=cancel_event,
                label_prefix="[Dir] ",
            )

            paired_count = min(len(ext_left.object_points), len(ext_right.object_points))
            if (
                len(ext_left.object_points) != len(ext_right.object_points)
                or paired_count < 3
            ):
                raise RuntimeError(
                    f"Pares estéreo inconsistentes: Esquerda detectou {len(ext_left.object_points)}/{ext_left.total_images} "
                    f"e Direita detectou {len(ext_right.object_points)}/{ext_right.total_images}."
                )

            if ext_left.image_size != ext_right.image_size:
                raise RuntimeError(
                    f"Resolução divergente entre Esquerda {ext_left.image_size} e Direita {ext_right.image_size}."
                )

            if cancel_event and cancel_event.is_set():
                raise InterruptedError("CANCELLED_BY_USER")

            logger.info("Calculando intrínsecos individuais e geometria epipolar estéreo...")
            _, mtx_l, dist_l, _, _ = cv2.calibrateCamera(
                ext_left.object_points,
                ext_left.image_points,
                ext_left.image_size,
                None,
                None,
            )
            _, mtx_r, dist_r, _, _ = cv2.calibrateCamera(
                ext_right.object_points,
                ext_right.image_points,
                ext_right.image_size,
                None,
                None,
            )

            criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 100, 1e-5)
            rms_stereo, _, _, _, _, rot_mat, t_vec, _, _ = cv2.stereoCalibrate(
                ext_left.object_points,
                ext_left.image_points,
                ext_right.image_points,
                mtx_l,
                dist_l,
                mtx_r,
                dist_r,
                ext_left.image_size,
                criteria=criteria,
                flags=cv2.CALIB_FIX_INTRINSIC,
            )

            output_project_dir.mkdir(parents=True, exist_ok=True)
            proj_name = output_project_dir.name

            params_left = format_colmap_opencv_params(mtx_l, dist_l)
            params_right = format_colmap_opencv_params(mtx_r, dist_r)
            (output_project_dir / f"{proj_name}_ESQUERDA.txt").write_text(
                params_left + "\n", encoding="utf-8"
            )
            (output_project_dir / f"{proj_name}_DIREITA.txt").write_text(
                params_right + "\n", encoding="utf-8"
            )

            baseline_mm = float(np.linalg.norm(t_vec))
            baseline_m = baseline_mm / 1000.0
            t_meters = [float(v) / 1000.0 for v in t_vec.ravel()]
            q_colmap = _rotation_matrix_to_quaternion(rot_mat)

            extrinsics_content = (
                f"RMS_STEREO_PX: {rms_stereo:.6f}\n"
                f"BASELINE_MM: {baseline_mm:.12f}\n"
                f"BASELINE_METERS: {baseline_m:.12f}\n"
                f"T_VEC_MM (X, Y, Z): {t_vec.ravel().tolist()}\n"
                f"R_MAT:\n{np.array2string(rot_mat, precision=12, separator=',')}\n"
            )
            (output_project_dir / f"{proj_name}_RELATION.txt").write_text(
                extrinsics_content, encoding="utf-8"
            )

            rig_data = [
                {
                    "cameras": [
                        {"image_prefix": "direita/", "ref_sensor": True},
                        {
                            "image_prefix": "esquerda/",
                            "cam_from_rig_translation": t_meters,
                            "cam_from_rig_rotation": q_colmap,
                        },
                    ]
                }
            ]
            (output_project_dir / "rig_config.json").write_text(
                json.dumps(rig_data, indent=4), encoding="utf-8"
            )

            logger.info(
                f"Calibração Estéreo concluída (Baseline: {baseline_mm:.2f} mm / {baseline_m:.5f} m, RMS: {rms_stereo:.4f} px)."
            )
            return {
                "success": True,
                "output_dir": str(output_project_dir),
                "baseline_mm": baseline_mm,
                "baseline_meters": baseline_m,
                "rms_error": float(rms_stereo),
                "paired_images": paired_count,
                "elapsed_seconds": stats.elapsed_seconds,
            }
        except InterruptedError:
            safe_cleanup_session(output_project_dir, input_dir=left_dir)
            raise
