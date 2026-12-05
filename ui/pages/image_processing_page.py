from typing import Any

import flet as ft

from src.image_processing.processor import FILTER_REGISTRY
from ui.components.tool_page import PickerSpec, build_single_picker_card
from ui.controllers.base_controller import JobContext
from ui.controllers.image_processing_controller import (
    ImageProcessingController,
    ImageProcessingParams,
)
from ui.theme import (
    BUTTON_HEIGHT,
    COLOR_CARD_BG,
    COLOR_ICON,
    COLOR_PRIMARY,
    COLOR_SUBTEXT,
    COLOR_TEXT,
    FORM_WIDTH,
)


def create_image_processing_page(
    page: ft.Page, selected_paths: dict[str, Any]
) -> ft.Container:
    """Constrói a página de pré-processamento e filtragem de imagens."""
    controller = ImageProcessingController()

    pickers = [
        PickerSpec(
            title="Pasta de Entrada",
            icon=ft.Icons.PHOTO_LIBRARY_ROUNDED,
            path_key="img_proc_input_dir",
            is_directory=True,
        ),
        PickerSpec(
            title="Pasta de Saída",
            icon=ft.Icons.FOLDER_ROUNDED,
            path_key="img_proc_output_dir",
            is_directory=True,
        ),
    ]

    picker_cards: list[ft.Control] = [
        build_single_picker_card(page, selected_paths, spec) for spec in pickers
    ]

    checkboxes: dict[str, ft.Checkbox] = {
        filter_key: ft.Checkbox(
            label=label,
            value=False,
            active_color=COLOR_PRIMARY,
        )
        for filter_key, (label, _, _) in FILTER_REGISTRY.items()
    }

    btn_action = ft.Button(
        content="Processar Imagens",
        icon=ft.Icons.PLAY_ARROW_ROUNDED,
        bgcolor=COLOR_PRIMARY,
        color=COLOR_TEXT,
        width=FORM_WIDTH - 50,
        height=BUTTON_HEIGHT,
    )

    def _on_action_hover(e: Any) -> None:
        is_hovered = e.data in (True, "true")
        e.control.shadow = (
            ft.BoxShadow(
                blur_radius=14,
                spread_radius=1,
                color=ft.Colors.with_opacity(0.55, COLOR_PRIMARY),
                blur_style=ft.BlurStyle.NORMAL,
            )
            if is_hovered
            else None
        )
        e.control.update()

    def _on_execute(_: Any) -> None:
        selected = [
            key for key, chk in checkboxes.items() if bool(chk.value)
        ]
        controller.execute(
            JobContext(page=page, selected_paths=selected_paths),
            ImageProcessingParams(selected_filters=selected),
        )

    btn_action.on_click = _on_execute

    btn_wrapper = ft.Container(
        content=btn_action,
        border_radius=BUTTON_HEIGHT / 2,
        on_hover=_on_action_hover,
    )

    body: list[ft.Control] = [
        ft.Row(
            controls=[
                ft.Icon(ft.Icons.AUTO_FIX_HIGH_ROUNDED, size=26, color=COLOR_ICON),
                ft.Text(
                    "Processamento de Imagens",
                    size=20,
                    weight=ft.FontWeight.BOLD,
                    color=COLOR_TEXT,
                ),
            ],
            alignment=ft.MainAxisAlignment.CENTER,
            spacing=10,
        ),
        ft.Container(
            height=1,
            bgcolor=ft.Colors.with_opacity(0.35, COLOR_PRIMARY),
        ),
        ft.Column(
            controls=picker_cards,
            spacing=10,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        ),
        ft.Container(
            padding=ft.Padding.only(top=4),
            content=ft.Column(
                controls=[
                    ft.Text(
                        "Processamentos disponíveis:",
                        size=13,
                        weight=ft.FontWeight.W_600,
                        color=COLOR_SUBTEXT,
                    ),
                    *checkboxes.values(),
                ],
                spacing=2,
                horizontal_alignment=ft.CrossAxisAlignment.START,
            ),
        ),
        ft.Container(height=4),
        btn_wrapper,
    ]

    return ft.Container(
        expand=True,
        alignment=ft.Alignment.CENTER,
        padding=20,
        content=ft.Container(
            width=FORM_WIDTH,
            padding=25,
            bgcolor=COLOR_CARD_BG,
            border=ft.Border.all(1, ft.Colors.with_opacity(0.65, COLOR_PRIMARY)),
            border_radius=14,
            content=ft.Column(
                body,
                spacing=14,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            ),
        ),
    )
