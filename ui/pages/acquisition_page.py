from typing import Any

import flet as ft

from src.formats import SUPPORTED_VIDEO_EXTENSIONS
from ui.components.tool_page import PickerSpec, build_tool_page
from ui.controllers.acquisition_controller import (
    AcquisitionController,
    AcquisitionParams,
)


def create_extract_frames_page(
    page: ft.Page, selected_paths: dict[str, Any]
) -> ft.Container:
    """Constrói a página de extração e amostragem temporal de frames de vídeo."""
    tf_acq_fps = ft.TextField(
        label="FPS Desejado",
        value="5",
        width=130,
    )

    allowed_video_exts = sorted(ext.lstrip(".") for ext in SUPPORTED_VIDEO_EXTENSIONS)

    return build_tool_page(
        page=page,
        selected_paths=selected_paths,
        controller=AcquisitionController(),
        title="Decomposição Temporal de Vídeo",
        header_icon=ft.Icons.THEATERS_ROUNDED,
        action_label="Extrair Frames",
        action_icon=ft.Icons.PLAY_ARROW_ROUNDED,
        project_hint="Ex: amostragem_video",
        extra_project_controls=[tf_acq_fps],
        pickers=[
            PickerSpec(
                title="Vídeo de Origem",
                icon=ft.Icons.VIDEO_FILE_ROUNDED,
                path_key="video",
                is_directory=False,
                allowed_extensions=allowed_video_exts,
            ),
            PickerSpec(
                title="Pasta de Destino",
                icon=ft.Icons.FOLDER_ROUNDED,
                path_key="output_dir",
                is_directory=True,
            ),
        ],
        get_params_with_project=lambda proj: AcquisitionParams(
            project_name=proj,
            fps_str=tf_acq_fps.value or "",
        ),
    )
