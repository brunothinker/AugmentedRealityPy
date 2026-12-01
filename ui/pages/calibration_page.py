from typing import Any

import flet as ft

from ui.components.tool_page import PickerSpec, build_tool_page
from ui.controllers.calibration_controller import (
    MonoCalibrationController,
    MonoCalibrationParams,
    StereoCalibrationController,
    StereoCalibrationParams,
)


def _build_chessboard_inputs() -> tuple[ft.TextField, ft.TextField, ft.TextField, ft.Row]:
    tf_cols = ft.TextField(
        label="Quinas Largura",
        value="9",
        hint_text="Ex: 9",
        expand=True,
    )
    tf_rows = ft.TextField(
        label="Quinas Altura",
        value="6",
        hint_text="Ex: 6",
        expand=True,
    )
    tf_square_mm = ft.TextField(
        label="Quadrado (mm)",
        value="25.0",
        hint_text="Ex: 25.0",
        expand=True,
    )
    row = ft.Row(
        controls=[tf_cols, tf_rows, tf_square_mm],
        spacing=10,
    )
    return tf_cols, tf_rows, tf_square_mm, row


def create_mono_calibration_page(
    page: ft.Page, selected_paths: dict[str, Any]
) -> ft.Container:
    """Constrói a página de calibração intrínseca monocular."""
    tf_cols, tf_rows, tf_square_mm, board_row = _build_chessboard_inputs()

    return build_tool_page(
        page=page,
        selected_paths=selected_paths,
        controller=MonoCalibrationController(),
        title="Calibração Monocular de Câmera",
        header_icon=ft.Icons.PHOTO_CAMERA_ROUNDED,
        action_label="Calibrar Câmera Monocular",
        action_icon=ft.Icons.PLAY_ARROW_ROUNDED,
        project_default="calibracao_mono",
        pickers=[
            PickerSpec(
                title="Imagens do Tabuleiro",
                icon=ft.Icons.GRID_ON_ROUNDED,
                path_key="mono_cal_images",
            ),
            PickerSpec(
                title="Pasta de Destino",
                icon=ft.Icons.FOLDER_ROUNDED,
                path_key="mono_cal_out",
            ),
        ],
        bottom_controls=[board_row],
        get_params_with_project=lambda proj: MonoCalibrationParams(
            project_name=proj,
            board_cols_str=tf_cols.value or "",
            board_rows_str=tf_rows.value or "",
            square_size_mm_str=tf_square_mm.value or "",
        ),
    )


def create_stereo_calibration_page(
    page: ft.Page, selected_paths: dict[str, Any]
) -> ft.Container:
    """Constrói a página de calibração estéreo (intrínsecos e extrínsecos)."""
    tf_cols, tf_rows, tf_square_mm, board_row = _build_chessboard_inputs()

    return build_tool_page(
        page=page,
        selected_paths=selected_paths,
        controller=StereoCalibrationController(),
        title="Calibração Estéreo de Câmeras",
        header_icon=ft.Icons.JOIN_INNER_ROUNDED,
        action_label="Calibrar Par Estéreo",
        action_icon=ft.Icons.PLAY_ARROW_ROUNDED,
        project_default="calibracao_stereo",
        pickers=[
            PickerSpec(
                title="Tabuleiro — Câmera Esquerda",
                icon=ft.Icons.GRID_ON_ROUNDED,
                path_key="stereo_cal_left",
            ),
            PickerSpec(
                title="Tabuleiro — Câmera Direita",
                icon=ft.Icons.GRID_ON_ROUNDED,
                path_key="stereo_cal_right",
            ),
            PickerSpec(
                title="Pasta de Destino",
                icon=ft.Icons.FOLDER_ROUNDED,
                path_key="stereo_cal_out",
            ),
        ],
        bottom_controls=[board_row],
        get_params_with_project=lambda proj: StereoCalibrationParams(
            project_name=proj,
            board_cols_str=tf_cols.value or "",
            board_rows_str=tf_rows.value or "",
            square_size_mm_str=tf_square_mm.value or "",
        ),
    )
