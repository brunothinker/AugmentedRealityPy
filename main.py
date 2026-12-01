from typing import Any

import flet as ft

from ui.app_layout import create_app_layout


def start_gui() -> None:
    """Inicializa a janela principal da aplicação desktop em Flet."""

    async def main_ui(page: ft.Page) -> None:
        page.title = "Augmented Reality - UFOP"
        page.theme_mode = ft.ThemeMode.DARK
        page.window.width = 680
        page.window.height = 880
        page.window.min_width = 620
        page.window.min_height = 760
        await page.window.center()

        selected_paths: dict[str, Any] = {}
        page.add(create_app_layout(page, selected_paths))

    ft.run(main_ui)


if __name__ == "__main__":
    start_gui()