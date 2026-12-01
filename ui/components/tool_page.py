from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import flet as ft

from ui.components.io_picker_card import create_io_picker_card
from ui.controllers.base_controller import BaseController, JobContext
from ui.theme import (
    BUTTON_HEIGHT,
    COLOR_CARD_BG,
    COLOR_ICON,
    COLOR_PRIMARY,
    COLOR_SUBTEXT,
    COLOR_TEXT,
    FORM_WIDTH,
)


@dataclass(frozen=True)
class PickerSpec:
    """Especificação declarativa de um seletor de arquivo ou diretório.

    Attributes:
        title: Título exibido no card e na janela nativa de seleção.
        icon: Ícone exibido no card.
        path_key: Chave usada para persistir o Path escolhido em selected_paths.
        is_directory: Define se o seletor escolhe uma pasta (True) ou arquivo (False).
        allowed_extensions: Lista opcional de extensões permitidas sem ponto (ex.: ['mp4']).
        placeholder: Texto exibido enquanto nenhum caminho for selecionado.
    """

    title: str
    icon: ft.IconData
    path_key: str
    is_directory: bool = True
    allowed_extensions: list[str] | None = None
    placeholder: str = "Nenhum selecionado"


def build_single_picker_card(
    page: ft.Page,
    selected_paths: dict[str, Any],
    spec: PickerSpec,
) -> ft.Container:
    """Constrói um card individual de seleção de arquivo ou pasta vinculado a selected_paths.

    Args:
        page: Instância ativa da página Flet.
        selected_paths: Dicionário compartilhado que armazena os caminhos selecionados.
        spec: Configuração do seletor definida via PickerSpec.

    Returns:
        Container Flet configurado com o FilePicker assíncrono.
    """
    existing = selected_paths.get(spec.path_key)
    is_valid = isinstance(existing, Path) and existing.exists()
    display_text = (
        (existing.name or str(existing))
        if isinstance(existing, Path) and existing.exists()
        else spec.placeholder
    )
    lbl_path = ft.Text(
        display_text,
        size=11,
        color=COLOR_TEXT if is_valid else COLOR_SUBTEXT,
        max_lines=1,
        overflow=ft.TextOverflow.ELLIPSIS,
    )

    async def _open_picker(_: Any) -> None:
        picker = ft.FilePicker()
        services = getattr(page, "services", None)
        if isinstance(services, list):
            services.append(picker)
            page.update()

        try:
            chosen: Path | None = None
            if spec.is_directory:
                dir_path = await picker.get_directory_path(dialog_title=spec.title)
                if dir_path:
                    chosen = Path(dir_path)
            else:
                files = await picker.pick_files(
                    dialog_title=spec.title,
                    allow_multiple=False,
                    allowed_extensions=spec.allowed_extensions,
                )
                if files:
                    file_path = files[0].path
                    if file_path:
                        chosen = Path(file_path)

            if chosen is not None:
                selected_paths[spec.path_key] = chosen
                lbl_path.value = chosen.name or str(chosen)
                lbl_path.color = COLOR_TEXT
                if lbl_path.page:
                    lbl_path.update()
        finally:
            if isinstance(services, list) and picker in services:
                services.remove(picker)

    return create_io_picker_card(
        title=spec.title,
        icon=spec.icon,
        lbl_path=lbl_path,
        on_click_action=_open_picker,
    )


def build_tool_page(
    page: ft.Page,
    selected_paths: dict[str, Any],
    controller: BaseController,
    title: str,
    header_icon: ft.IconData,
    action_label: str,
    pickers: Sequence[PickerSpec],
    *,
    action_icon: ft.IconData = ft.Icons.PLAY_ARROW,
    project_default: str = "",
    project_hint: str | None = None,
    extra_project_controls: Sequence[ft.Control] = (),
    bottom_controls: Sequence[ft.Control] = (),
    get_params_with_project: Callable[[str], Any] | None = None,
) -> ft.Container:
    """Constrói o formulário padrão das ferramentas de processamento da aplicação.

    Args:
        page: Instância ativa da página Flet.
        selected_paths: Dicionário compartilhado com os caminhos selecionados pelo usuário.
        controller: Controller responsável por validar e executar a tarefa.
        title: Título exibido no cabeçalho do formulário.
        header_icon: Ícone exibido ao lado do título.
        action_label: Rótulo do botão principal de execução.
        pickers: Sequência de seletores de arquivos/pastas exibidos no topo do formulário.
        action_icon: Ícone exibido no botão principal.
        project_default: Valor inicial preenchido no campo Nome do Projeto.
        project_hint: Texto de dica exibido quando o campo Nome do Projeto está vazio.
        extra_project_controls: Controles exibidos na mesma linha do Nome do Projeto.
        bottom_controls: Controles adicionais exibidos abaixo do Nome do Projeto.
        get_params_with_project: Função opcional que empacota o nome do projeto com outros parâmetros.

    Returns:
        Container Flet centralizado contendo o card completo da ferramenta.
    """
    tf_project = ft.TextField(
        label="Nome do Projeto",
        value=project_default,
        hint_text=project_hint,
        expand=True,
    )

    project_row_controls: list[ft.Control] = [tf_project, *extra_project_controls]
    picker_cards: list[ft.Control] = [
        build_single_picker_card(page, selected_paths, spec) for spec in pickers
    ]

    btn_action = ft.Button(
        content=action_label,
        icon=action_icon,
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
        proj_val = tf_project.value or ""
        params = (
            get_params_with_project(proj_val)
            if get_params_with_project is not None
            else proj_val
        )
        controller.execute(
            JobContext(page=page, selected_paths=selected_paths),
            params,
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
                ft.Icon(header_icon, size=26, color=COLOR_ICON),
                ft.Text(
                    title,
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
        ft.Row(
            controls=project_row_controls,
            spacing=10,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        *bottom_controls,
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
