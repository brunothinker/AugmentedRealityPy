import threading
from dataclasses import dataclass
from typing import Any

from src.camera_calibration.mono_calibration import run_mono_calibration
from src.camera_calibration.stereo_calibration import run_stereo_calibration
from ui.components.execution_dialog import ExecutionDialog
from ui.controllers.base_controller import BaseController, JobContext


@dataclass(frozen=True)
class MonoCalibrationParams:
    """Parâmetros coletados na tela de calibração monocular."""

    project_name: str
    board_cols_str: str
    board_rows_str: str
    square_size_mm_str: str


@dataclass(frozen=True)
class StereoCalibrationParams:
    """Parâmetros coletados na tela de calibração estéreo."""

    project_name: str
    board_cols_str: str
    board_rows_str: str
    square_size_mm_str: str


def _parse_chessboard_fields(
    controller: BaseController,
    ctx: JobContext,
    cols_str: str,
    rows_str: str,
    square_mm_str: str,
) -> tuple[tuple[int, int], float] | None:
    try:
        cols = int(cols_str.strip())
        rows = int(rows_str.strip())
        if cols < 2 or rows < 2:
            raise ValueError
    except ValueError:
        controller.show_toast(
            ctx.page,
            "Informe dimensões internas válidas do tabuleiro (ex.: 9 x 6).",
            True,
        )
        return None

    try:
        square_mm = float(square_mm_str.strip().replace(",", "."))
        if square_mm <= 0:
            raise ValueError
    except ValueError:
        controller.show_toast(
            ctx.page,
            "Informe um tamanho positivo para o quadrado do tabuleiro (em mm).",
            True,
        )
        return None

    return (cols, rows), square_mm


class MonoCalibrationController(BaseController):
    """Controller responsável pela calibração intrínseca de câmera única."""

    dialog_title = "Calibração Monocular de Câmera"
    running_msg = "Detectando quinas do tabuleiro..."
    success_msg = "✅ Calibração Monocular concluída com sucesso!"
    fail_msg = "❌ Falha na calibração monocular."
    cancel_msg = "⚠️ Calibração Monocular cancelada. Pasta de saída removida."

    def validate_and_prepare(
        self, ctx: JobContext, params: MonoCalibrationParams
    ) -> dict[str, Any] | None:
        proj_name = self.validate_project_name(ctx.page, params.project_name)
        if not proj_name:
            return None

        images_dir = self.validate_path_exists(
            ctx.page,
            ctx.selected_paths.get("mono_cal_images"),
            "Selecione a pasta com as fotos do tabuleiro de calibração!",
        )
        if not images_dir:
            return None

        parsed = _parse_chessboard_fields(
            self,
            ctx,
            params.board_cols_str,
            params.board_rows_str,
            params.square_size_mm_str,
        )
        if parsed is None:
            return None

        out_dir = self.validate_required_output_dir(
            ctx.page,
            ctx.selected_paths.get("mono_cal_out"),
            folder_name=proj_name,
        )
        if not out_dir:
            return None

        board_dims, square_mm = parsed
        return {
            "in_dir": images_dir,
            "out_dir": out_dir,
            "board_dimensions": board_dims,
            "square_size_mm": square_mm,
        }

    def run_engine(
        self,
        plan: dict[str, Any],
        dialog: ExecutionDialog | None,
        cancel_event: threading.Event,
    ) -> dict[str, Any]:
        progress_cb = self.make_batch_progress(dialog, cancel_event, "Processando")
        return run_mono_calibration(
            input_dir=plan["in_dir"],
            output_project_dir=plan["out_dir"],
            board_dimensions=plan["board_dimensions"],
            square_size_mm=plan["square_size_mm"],
            progress_callback=progress_cb,
            cancel_event=cancel_event,
        )


class StereoCalibrationController(BaseController):
    """Controller responsável pela calibração estéreo (intrínsecos + extrínsecos)."""

    dialog_title = "Calibração Estéreo de Câmeras"
    running_msg = "Detectando quinas nos pares estéreo..."
    success_msg = "✅ Calibração Estéreo concluída com sucesso!"
    fail_msg = "❌ Falha na calibração estéreo."
    cancel_msg = "⚠️ Calibração Estéreo cancelada. Pasta de saída removida."

    def validate_and_prepare(
        self, ctx: JobContext, params: StereoCalibrationParams
    ) -> dict[str, Any] | None:
        proj_name = self.validate_project_name(ctx.page, params.project_name)
        if not proj_name:
            return None

        left_dir = ctx.selected_paths.get("stereo_cal_left")
        right_dir = ctx.selected_paths.get("stereo_cal_right")
        if (
            not left_dir
            or not left_dir.exists()
            or not right_dir
            or not right_dir.exists()
        ):
            self.show_toast(
                ctx.page,
                "Selecione ambas as pastas do par estéreo (Esquerda e Direita)!",
                True,
            )
            return None

        parsed = _parse_chessboard_fields(
            self,
            ctx,
            params.board_cols_str,
            params.board_rows_str,
            params.square_size_mm_str,
        )
        if parsed is None:
            return None

        out_dir = self.validate_required_output_dir(
            ctx.page,
            ctx.selected_paths.get("stereo_cal_out"),
            folder_name=proj_name,
        )
        if not out_dir:
            return None

        board_dims, square_mm = parsed
        return {
            "in_dir": left_dir,
            "left_dir": left_dir,
            "right_dir": right_dir,
            "out_dir": out_dir,
            "board_dimensions": board_dims,
            "square_size_mm": square_mm,
        }

    def run_engine(
        self,
        plan: dict[str, Any],
        dialog: ExecutionDialog | None,
        cancel_event: threading.Event,
    ) -> dict[str, Any]:
        progress_cb = self.make_batch_progress(dialog, cancel_event, "Processando")
        return run_stereo_calibration(
            left_dir=plan["left_dir"],
            right_dir=plan["right_dir"],
            output_project_dir=plan["out_dir"],
            board_dimensions=plan["board_dimensions"],
            square_size_mm=plan["square_size_mm"],
            progress_callback=progress_cb,
            cancel_event=cancel_event,
        )
