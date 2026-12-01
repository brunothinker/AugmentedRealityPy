from collections.abc import Callable, Sequence
from typing import Any

import flet as ft

from ui.components.nav_row_card import build_nav_row_card


def create_home_page(
    page: ft.Page,
    selected_paths: dict[str, Any],
    on_navigate: Callable[[str], None],
    modules: Sequence[Any] = (),
) -> ft.Container:
    """Constrói a página inicial com a lista de módulos principais da aplicação.

    Args:
        page: Instância ativa da página Flet.
        selected_paths: Dicionário compartilhado de caminhos selecionados.
        on_navigate: Callback de navegação acionado ao selecionar um módulo.
        modules: Sequência de definições de módulos registrados em MODULE_REGISTRY.

    Returns:
        Container Flet centralizado com os cards de acesso aos módulos.
    """
    _ = (page, selected_paths)

    return ft.Container(
        expand=True,
        alignment=ft.Alignment.CENTER,
        padding=20,
        content=ft.Column(
            controls=[
                build_nav_row_card(
                    title=mod.title,
                    description=mod.description,
                    icon=mod.icon,
                    route_key=mod.route_key,
                    on_navigate=on_navigate,
                )
                for mod in modules
            ],
            spacing=12,
            alignment=ft.MainAxisAlignment.CENTER,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        ),
    )
