from typing import Any

import flet as ft

from ui.registry import resolve_parent_route
from ui.router import ROUTE_REGISTRY, build_page_view
from ui.theme import (
    COLOR_CARD_BG,
    COLOR_PRIMARY,
    COLOR_TEXT,
)


def _remove_stale_filepickers(page: ft.Page) -> None:
    """Remove serviços FilePicker residuais de page.services ao trocar de tela.

    Args:
        page: Instância ativa da página Flet.
    """
    services = getattr(page, "services", None)
    if isinstance(services, list):
        services[:] = [srv for srv in services if not isinstance(srv, ft.FilePicker)]


def create_app_layout(page: ft.Page, selected_paths: dict[str, Any]) -> ft.Container:
    """Constrói o layout principal da aplicação com barra superior e área de navegação.

    Args:
        page: Instância ativa da página Flet.
        selected_paths: Dicionário compartilhado que persiste caminhos entre telas.

    Returns:
        Container Flet raiz da interface gráfica.
    """
    current_route: str = "home"

    btn_back = ft.IconButton(
        icon=ft.Icons.ARROW_BACK_IOS_NEW,
        icon_color=COLOR_PRIMARY,
        tooltip="Voltar",
        visible=False,
        on_click=lambda _: go_back(),
    )

    lbl_page_title = ft.Text(
        value="",
        size=20,
        weight=ft.FontWeight.BOLD,
        color=COLOR_TEXT,
        text_align=ft.TextAlign.CENTER,
    )

    content_area = ft.Container(expand=True)

    def update_header_and_content() -> None:
        route_info = ROUTE_REGISTRY.get(current_route)
        parent_route = resolve_parent_route(current_route)

        lbl_page_title.value = (
            str(route_info["title"]) if route_info else "Visão Computacional 3D"
        )
        btn_back.visible = parent_route is not None

        _remove_stale_filepickers(page)
        content_area.content = build_page_view(
            route_key=current_route,
            page=page,
            selected_paths=selected_paths,
            on_navigate=navigate_to,
        )
        page.update()

    def navigate_to(target_route: str) -> None:
        nonlocal current_route
        current_route = target_route
        update_header_and_content()

    def go_back() -> None:
        parent_route = resolve_parent_route(current_route)
        if parent_route is not None:
            navigate_to(parent_route)

    def on_keyboard_event(e: ft.KeyboardEvent) -> None:
        if e.key == "Escape":
            go_back()

    page.on_keyboard_event = on_keyboard_event

    header_bar = ft.Container(
        height=60,
        padding=ft.Padding.symmetric(horizontal=15),
        bgcolor=COLOR_CARD_BG,
        border_radius=8,
        content=ft.Row(
            [
                ft.Container(
                    content=btn_back, width=50, alignment=ft.Alignment.CENTER_LEFT
                ),
                ft.Container(
                    content=lbl_page_title, expand=True, alignment=ft.Alignment.CENTER
                ),
                ft.Container(width=50),
            ],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
    )

    update_header_and_content()

    return ft.Container(
        expand=True,
        padding=10,
        content=ft.Column(
            [
                header_bar,
                ft.Container(height=10),
                content_area,
            ],
            expand=True,
        ),
    )
