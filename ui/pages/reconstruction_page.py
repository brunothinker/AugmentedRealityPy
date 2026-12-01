from typing import Any

import flet as ft

from ui.components.tool_page import (
    PickerSpec,
    build_single_picker_card,
    build_tool_page,
)
from ui.controllers.reconstruction_controller import (
    MonoReconstructionController,
    MonoReconstructionParams,
    StereoReconstructionController,
    StereoReconstructionParams,
)
from ui.theme import COLOR_PRIMARY


def _build_yaml_config_controls(
    page: ft.Page,
    selected_paths: dict[str, Any],
    config_path_key: str,
) -> tuple[ft.Checkbox, list[ft.Control]]:
    """Constrói o checkbox 'Usar config padrão' e o seletor condicional de arquivo YAML.

    Quando o checkbox está marcado, o seletor fica oculto e o pipeline utiliza
    'resources/colmap_config.yaml'. Ao desmarcar, exibe o card para escolher um YAML
    customizado.

    Args:
        page: Instância ativa da página Flet.
        selected_paths: Dicionário compartilhado que armazena os caminhos selecionados.
        config_path_key: Chave usada para salvar o Path do YAML em selected_paths.

    Returns:
        Tupla contendo o controle ft.Checkbox e a lista de controles visuais associados.
    """
    placeholder = "Nenhum arquivo YAML selecionado"
    yaml_spec = PickerSpec(
        title="Arquivo de Configuração (.yaml)",
        icon=ft.Icons.TUNE_ROUNDED,
        path_key=config_path_key,
        is_directory=False,
        allowed_extensions=["yaml", "yml"],
        placeholder=placeholder,
    )

    yaml_picker_wrapper = ft.Container(
        content=build_single_picker_card(
            page=page,
            selected_paths=selected_paths,
            spec=yaml_spec,
        ),
        visible=False,
    )

    def _reset_custom_yaml_selection() -> None:
        selected_paths.pop(config_path_key, None)
        yaml_picker_wrapper.content = build_single_picker_card(
            page=page,
            selected_paths=selected_paths,
            spec=yaml_spec,
        )

    def _on_toggle_default(e: Any) -> None:
        use_default = bool(e.control.value)
        yaml_picker_wrapper.visible = not use_default
        if use_default:
            _reset_custom_yaml_selection()
        if yaml_picker_wrapper.page:
            yaml_picker_wrapper.update()

    chk_default_config = ft.Checkbox(
        label="Usar config padrão",
        value=True,
        active_color=COLOR_PRIMARY,
        on_change=_on_toggle_default,
    )

    controls: list[ft.Control] = [
        ft.Row(
            controls=[chk_default_config],
            alignment=ft.MainAxisAlignment.START,
        ),
        yaml_picker_wrapper,
    ]
    return chk_default_config, controls


def create_mono_reconstruction_page(
    page: ft.Page, selected_paths: dict[str, Any]
) -> ft.Container:
    """Constrói a página de reconstrução 3D monocular (Structure from Motion).

    Args:
        page: Instância ativa da página Flet.
        selected_paths: Dicionário compartilhado de caminhos selecionados.

    Returns:
        Container Flet configurado com o formulário da reconstrução monocular.
    """
    chk_default_config, config_controls = _build_yaml_config_controls(
        page=page,
        selected_paths=selected_paths,
        config_path_key="mono_rec_config",
    )

    return build_tool_page(
        page=page,
        selected_paths=selected_paths,
        controller=MonoReconstructionController(),
        title="Reconstrução Monocular (3D)",
        header_icon=ft.Icons.PHOTO_CAMERA_ROUNDED,
        action_label="Executar Reconstrução Monocular",
        action_icon=ft.Icons.PLAY_ARROW_ROUNDED,
        project_default="meu_projeto_mono_3d",
        pickers=[
            PickerSpec(
                title="Pasta de Imagens",
                icon=ft.Icons.PHOTO_LIBRARY_ROUNDED,
                path_key="mono_rec_images",
            ),
            PickerSpec(
                title="Pasta de Destino",
                icon=ft.Icons.FOLDER_ROUNDED,
                path_key="mono_rec_out",
            ),
        ],
        bottom_controls=config_controls,
        get_params_with_project=lambda proj: MonoReconstructionParams(
            project_name=proj,
            use_default_config=bool(chk_default_config.value),
        ),
    )


def create_stereo_reconstruction_page(
    page: ft.Page, selected_paths: dict[str, Any]
) -> ft.Container:
    """Constrói a página de reconstrução 3D estéreo com seleção automática por pasta raiz.

    O usuário seleciona apenas a pasta raiz contendo 2 subpastas (uma para cada câmera
    do par estéreo) e informa a distância física (baseline) entre as lentes em metros.

    Args:
        page: Instância ativa da página Flet.
        selected_paths: Dicionário compartilhado de caminhos selecionados.

    Returns:
        Container Flet configurado com o formulário da reconstrução estéreo.
    """
    tf_baseline = ft.TextField(
        label="Baseline (Distância entre Câmeras em Metros)",
        value="0.10",
        expand=True,
    )

    chk_default_config, config_controls = _build_yaml_config_controls(
        page=page,
        selected_paths=selected_paths,
        config_path_key="stereo_rec_config",
    )

    return build_tool_page(
        page=page,
        selected_paths=selected_paths,
        controller=StereoReconstructionController(),
        title="Reconstrução Estéreo (3D)",
        header_icon=ft.Icons.JOIN_INNER_ROUNDED,
        action_label="Executar Reconstrução Estéreo",
        action_icon=ft.Icons.PLAY_ARROW_ROUNDED,
        project_default="meu_projeto_stereo_3d",
        pickers=[
            PickerSpec(
                title="Pasta Raiz do Par Estéreo (2 subpastas)",
                icon=ft.Icons.PHOTO_LIBRARY_ROUNDED,
                path_key="stereo_rec_root",
            ),
            PickerSpec(
                title="Pasta de Destino",
                icon=ft.Icons.FOLDER_ROUNDED,
                path_key="stereo_rec_out",
            ),
        ],
        bottom_controls=[
            ft.Row([tf_baseline]),
            *config_controls,
        ],
        get_params_with_project=lambda proj: StereoReconstructionParams(
            project_name=proj,
            baseline_str=tf_baseline.value or "",
            use_default_config=bool(chk_default_config.value),
        ),
    )
