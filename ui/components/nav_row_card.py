from collections.abc import Callable
from typing import Any

import flet as ft

from ui.theme import (
    COLOR_CARD_BG,
    COLOR_CARD_HOVER,
    COLOR_PRIMARY,
    COLOR_SUBTEXT,
    COLOR_TEXT,
)

NAV_ROW_CARD_WIDTH = 580


def build_nav_row_card(
    title: str,
    description: str,
    icon: ft.IconData,
    route_key: str,
    on_navigate: Callable[[str], None],
    width: int = NAV_ROW_CARD_WIDTH,
) -> ft.Container:
    """Constrói um card horizontal de navegação para a tela inicial e menus de hub.

    Args:
        title: Título principal exibido no card.
        description: Descrição resumida da funcionalidade do módulo.
        icon: Ícone vetorial exibido à esquerda.
        route_key: Chave da rota de destino acionada ao clicar no card.
        on_navigate: Callback responsável por realizar a navegação entre rotas.
        width: Largura fixa do card em pixels.

    Returns:
        Container Flet configurado com estilo, hover e ação de clique.
    """
    chevron = ft.Icon(
        ft.Icons.CHEVRON_RIGHT_ROUNDED,
        size=22,
        color=COLOR_SUBTEXT,
    )
    icon_badge = ft.Container(
        content=ft.Icon(icon, size=22, color=COLOR_PRIMARY),
        width=44,
        height=44,
        alignment=ft.Alignment.CENTER,
        border_radius=12,
        bgcolor=ft.Colors.with_opacity(0.14, COLOR_PRIMARY),
        border=ft.Border.all(1, ft.Colors.with_opacity(0.28, COLOR_PRIMARY)),
    )

    def on_hover(e: Any) -> None:
        is_hovered = e.data in (True, "true")
        e.control.bgcolor = COLOR_CARD_HOVER if is_hovered else COLOR_CARD_BG
        e.control.border = ft.Border.all(
            1,
            ft.Colors.with_opacity(0.75, COLOR_PRIMARY)
            if is_hovered
            else ft.Colors.with_opacity(0.18, ft.Colors.OUTLINE),
        )
        e.control.shadow = (
            ft.BoxShadow(
                blur_radius=16,
                spread_radius=0,
                color=ft.Colors.with_opacity(0.28, COLOR_PRIMARY),
                offset=ft.Offset(0, 4),
            )
            if is_hovered
            else None
        )
        chevron.color = COLOR_PRIMARY if is_hovered else COLOR_SUBTEXT
        e.control.update()

    return ft.Container(
        width=width,
        padding=ft.Padding.symmetric(horizontal=18, vertical=14),
        bgcolor=COLOR_CARD_BG,
        border=ft.Border.all(1, ft.Colors.with_opacity(0.18, ft.Colors.OUTLINE)),
        border_radius=14,
        ink=True,
        animate=ft.Animation(140, ft.AnimationCurve.EASE_OUT),
        on_click=lambda _: on_navigate(route_key),
        on_hover=on_hover,
        content=ft.Row(
            controls=[
                icon_badge,
                ft.Column(
                    controls=[
                        ft.Text(
                            title,
                            size=15,
                            weight=ft.FontWeight.W_600,
                            color=COLOR_TEXT,
                            max_lines=1,
                            overflow=ft.TextOverflow.ELLIPSIS,
                        ),
                        ft.Text(
                            description,
                            size=12,
                            color=COLOR_SUBTEXT,
                            max_lines=2,
                            overflow=ft.TextOverflow.ELLIPSIS,
                        ),
                    ],
                    spacing=3,
                    expand=True,
                ),
                chevron,
            ],
            spacing=14,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
    )
