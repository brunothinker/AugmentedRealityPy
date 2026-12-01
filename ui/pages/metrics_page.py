from typing import Any

import flet as ft

from ui.components.tool_page import PickerSpec, build_tool_page
from ui.controllers.metrics_controller import (
    MetricsController,
    MetricsEvaluationParams,
)
from ui.theme import COLOR_PRIMARY


def create_metrics_page(
    page: ft.Page, selected_paths: dict[str, Any]
) -> ft.Container:
    """Constrói a página de avaliação quantitativa de projeções 3D.

    Permite selecionar a pasta do objeto projetado, a pasta das fotos reais de
    referência (Ground Truth) e a pasta de destino onde será salvo o relatório
    tabular (.log) e o CSV detalhado.

    Args:
        page: Instância ativa da página Flet.
        selected_paths: Dicionário compartilhado de caminhos selecionados.

    Returns:
        Container Flet configurado com o formulário de avaliação de métricas.
    """
    chk_solid_object = ft.Checkbox(
        label="Objeto maciço (ignorar furos internos)",
        value=False,
        active_color=COLOR_PRIMARY,
    )

    return build_tool_page(
        page=page,
        selected_paths=selected_paths,
        controller=MetricsController(),
        title="Avaliação de Métricas (3D → 2D)",
        header_icon=ft.Icons.ANALYTICS_ROUNDED,
        action_label="Executar Avaliação de Métricas",
        action_icon=ft.Icons.PLAY_ARROW_ROUNDED,
        project_default="avaliacao_metricas",
        pickers=[
            PickerSpec(
                title="Pasta do Objeto Projetado",
                icon=ft.Icons.CAMERA_ROUNDED,
                path_key="metrics_projection_dir",
                is_directory=True,
            ),
            PickerSpec(
                title="Fotos Reais (Ground Truth)",
                icon=ft.Icons.PHOTO_LIBRARY_ROUNDED,
                path_key="metrics_real_dir",
                is_directory=True,
            ),
            PickerSpec(
                title="Pasta de Destino",
                icon=ft.Icons.FOLDER_ROUNDED,
                path_key="metrics_out",
                is_directory=True,
            ),
        ],
        bottom_controls=[
            ft.Row(
                controls=[chk_solid_object],
                alignment=ft.MainAxisAlignment.START,
            )
        ],
        get_params_with_project=lambda proj: MetricsEvaluationParams(
            project_name=proj,
            solid_object=bool(chk_solid_object.value),
        ),
    )
