from collections.abc import Callable, Sequence
from typing import Any

import flet as ft

from ui.components.nav_row_card import build_nav_row_card
from ui.theme import COLOR_ICON, COLOR_SUBTEXT, COLOR_TEXT


def create_generic_hub_page(
    page: ft.Page,
    selected_paths: dict[str, Any],
    on_navigate: Callable[[str], None],
    main_icon: ft.IconData,
    title: str,
    subtitle: str,
    options: Sequence[Any],
) -> ft.Container:
    """Constrói uma página intermediária (hub) com sub-opções de um módulo.

    Args:
        page: Instância ativa da página Flet.
        selected_paths: Dicionário compartilhado de caminhos selecionados.
        on_navigate: Callback de navegação acionado ao clicar em uma sub-ferramenta.
        main_icon: Ícone principal exibido no cabeçalho do hub.
        title: Título do módulo.
        subtitle: Subtítulo explicativo exibido abaixo do título.
        options: Sequência de sub-opções (ModuleOption) disponíveis no hub.

    Returns:
        Container Flet contendo o cabeçalho e os cards das sub-ferramentas.
    """
    _ = (page, selected_paths)

    return ft.Container(
        expand=True,
        alignment=ft.Alignment.CENTER,
        padding=25,
        content=ft.Column(
            [
                ft.Icon(main_icon, size=46, color=COLOR_ICON),
                ft.Text(
                    title,
                    size=24,
                    weight=ft.FontWeight.BOLD,
                    color=COLOR_TEXT,
                ),
                ft.Text(subtitle, size=13, color=COLOR_SUBTEXT),
                ft.Container(height=12),
                ft.Column(
                    controls=[
                        build_nav_row_card(
                            title=opt.title,
                            description=opt.description,
                            icon=opt.icon,
                            route_key=opt.route_key,
                            on_navigate=on_navigate,
                        )
                        for opt in options
                    ],
                    spacing=12,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                ),
            ],
            spacing=6,
            alignment=ft.MainAxisAlignment.CENTER,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        ),
    )
