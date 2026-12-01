from typing import Any

import flet as ft

from ui.components.tool_page import PickerSpec, build_tool_page
from ui.controllers.projection_controller import ProjectionController


def create_projection_page(
    page: ft.Page, selected_paths: dict[str, Any]
) -> ft.Container:
    """Constrói a página de renderização de vistas sintéticas 3D."""
    return build_tool_page(
        page=page,
        selected_paths=selected_paths,
        controller=ProjectionController(),
        title="Projeção de Vistas Sintéticas",
        header_icon=ft.Icons.CAMERA_ROUNDED,
        action_label="Renderizar Projeções",
        action_icon=ft.Icons.CAMERA_ROUNDED,
        project_default="projecao_teste",
        pickers=[
            PickerSpec(
                title="Pasta Raiz da Reconstrução",
                icon=ft.Icons.VIEW_IN_AR_ROUNDED,
                path_key="reconstruction_dir",
                is_directory=True,
            ),
            PickerSpec(
                title="Pasta de Destino",
                icon=ft.Icons.FOLDER_ROUNDED,
                path_key="projection_out",
                is_directory=True,
            ),
        ],
    )
