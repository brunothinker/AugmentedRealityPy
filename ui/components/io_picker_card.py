from collections.abc import Callable
from typing import Any

import flet as ft

from ui.theme import (
    COLOR_CARD_HOVER,
    COLOR_PRIMARY,
    COLOR_TEXT,
)


def create_io_picker_card(
    title: str,
    icon: ft.IconData,
    lbl_path: ft.Text,
    on_click_action: Callable[[Any], Any],
) -> ft.Container:
    """Constrói uma faixa horizontal interativa para seleção de arquivo ou diretório.

    Args:
        title: Rótulo descritivo do campo de entrada ou saída.
        icon: Ícone exibido no emblema à esquerda.
        lbl_path: Controle de texto que exibe o caminho selecionado ou placeholder.
        on_click_action: Callback executado ao clicar no card.

    Returns:
        Container Flet estilizado para seleção de caminhos.
    """

    def _on_hover(e: Any) -> None:
        hovered = e.data in (True, "true")
        e.control.border = ft.Border.all(
            1,
            ft.Colors.with_opacity(0.75, COLOR_PRIMARY)
            if hovered
            else ft.Colors.with_opacity(0.28, COLOR_PRIMARY),
        )
        e.control.bgcolor = (
            COLOR_CARD_HOVER
            if hovered
            else ft.Colors.with_opacity(0.35, ft.Colors.BLACK)
        )
        e.control.update()

    return ft.Container(
        expand=True,
        bgcolor=ft.Colors.with_opacity(0.35, ft.Colors.BLACK),
        border=ft.Border.all(1, ft.Colors.with_opacity(0.28, COLOR_PRIMARY)),
        border_radius=12,
        padding=ft.Padding.symmetric(horizontal=14, vertical=11),
        ink=True,
        on_hover=_on_hover,
        on_click=on_click_action,
        content=ft.Row(
            controls=[
                ft.Container(
                    width=36,
                    height=36,
                    border_radius=9,
                    alignment=ft.Alignment.CENTER,
                    bgcolor=ft.Colors.with_opacity(0.14, COLOR_PRIMARY),
                    content=ft.Icon(icon, size=19, color=COLOR_PRIMARY),
                ),
                ft.Column(
                    controls=[
                        ft.Text(
                            title,
                            size=13,
                            weight=ft.FontWeight.W_600,
                            color=COLOR_TEXT,
                        ),
                        lbl_path,
                    ],
                    spacing=2,
                    expand=True,
                ),
            ],
            spacing=12,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
    )
