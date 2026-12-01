from collections.abc import Callable
from typing import Any

import flet as ft

from ui.registry import get_all_routes

ROUTE_REGISTRY = get_all_routes()


def build_page_view(
    route_key: str,
    page: ft.Page,
    selected_paths: dict[str, Any],
    on_navigate: Callable[[str], None],
) -> ft.Control:
    """Constrói o componente visual correspondente à rota solicitada.

    Args:
        route_key: Chave da rota a ser renderizada.
        page: Instância ativa da página Flet.
        selected_paths: Dicionário compartilhado de caminhos selecionados.
        on_navigate: Callback de navegação entre telas.

    Returns:
        Controle Flet correspondente à página encontrada ou mensagem de rota inválida.
    """
    route_info = ROUTE_REGISTRY.get(route_key)
    if not route_info:
        return ft.Container(
            content=ft.Text(
                f"Rota '{route_key}' não encontrada!", color="red", size=18
            ),
            alignment=ft.Alignment.CENTER,
        )

    builder: Callable[..., ft.Control] = route_info["builder"]
    if route_info.get("is_hub", False):
        return builder(page, selected_paths, on_navigate)

    return builder(page, selected_paths)
