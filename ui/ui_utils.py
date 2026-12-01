from pathlib import Path

import flet as ft

from ui.theme import COLOR_CARD_BG, COLOR_CARD_HOVER


def get_user_home_dir() -> str:
    """Retorna o caminho absoluto do diretório HOME do usuário atual.

    Returns:
        Caminho do diretório HOME em formato string.
    """
    return str(Path.home().resolve())


def apply_card_hover(e: ft.ControlEvent[ft.Container]) -> None:
    """Alterna a cor de fundo de um card interativo durante o evento de hover.

    Args:
        e: Evento de controle disparado pelo Flet no on_hover.
    """
    hovered = e.data in (True, "true")
    e.control.bgcolor = COLOR_CARD_HOVER if hovered else COLOR_CARD_BG
    e.control.update()
