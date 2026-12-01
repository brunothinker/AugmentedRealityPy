from typing import Any

import flet as ft

from ui.components.tool_page import (
    PickerSpec,
    build_single_picker_card,
    build_tool_page,
)
from ui.controllers.training_controller import TrainingController, TrainingParams
from ui.theme import COLOR_PRIMARY


def create_training_page(
    page: ft.Page, selected_paths: dict[str, Any]
) -> ft.Container:
    """Constrói a página de treinamento de modelos de detecção YOLO."""
    dataset_spec = PickerSpec(
        title="Pasta do Dataset (data.yaml ou images/ + labels/)",
        icon=ft.Icons.DATASET_ROUNDED,
        path_key="training_dataset_dir",
        is_directory=True,
    )

    dataset_picker_wrapper = ft.Container(
        content=build_single_picker_card(
            page=page,
            selected_paths=selected_paths,
            spec=dataset_spec,
        ),
        visible=False,
    )

    def _on_toggle_default_dataset(e: Any) -> None:
        use_default = bool(e.control.value)
        dataset_picker_wrapper.visible = not use_default
        if use_default:
            selected_paths.pop("training_dataset_dir", None)
            dataset_picker_wrapper.content = build_single_picker_card(
                page=page,
                selected_paths=selected_paths,
                spec=dataset_spec,
            )
        if dataset_picker_wrapper.page:
            dataset_picker_wrapper.update()

    chk_default_dataset = ft.Checkbox(
        label="Usar dataset padrão de referência (caixa)",
        value=True,
        active_color=COLOR_PRIMARY,
        on_change=_on_toggle_default_dataset,
    )

    chk_activate_metrics = ft.Checkbox(
        label="Ativar pesos treinados no módulo de Métricas (yolo_best.pt)",
        value=True,
        active_color=COLOR_PRIMARY,
    )

    dd_base_model = ft.Dropdown(
        label="Modelo Base (Arquitetura Pré-treinada)",
        value="yolov8n.pt",
        expand=True,
        options=[
            ft.dropdown.Option("yolov8n.pt", "YOLOv8n — Rápido e Leve"),
            ft.dropdown.Option("yolov8s.pt", "YOLOv8s — Equilibrado"),
            ft.dropdown.Option("yolo11n.pt", "YOLO11n — Moderno e Leve"),
            ft.dropdown.Option("yolo11s.pt", "YOLO11s — Moderno e Preciso"),
        ],
    )

    tf_epochs = ft.TextField(
        label="Número de Épocas",
        value="50",
        expand=True,
    )

    tf_imgsz = ft.TextField(
        label="Tamanho da Imagem (ImgSz em pixels)",
        value="640",
        expand=True,
    )

    tf_batch = ft.TextField(
        label="Tamanho do Lote (Batch Size)",
        value="16",
        expand=True,
    )

    return build_tool_page(
        page=page,
        selected_paths=selected_paths,
        controller=TrainingController(),
        title="Treinamento de Detector (YOLO)",
        header_icon=ft.Icons.MODEL_TRAINING_ROUNDED,
        action_label="Iniciar Treinamento YOLO",
        action_icon=ft.Icons.PLAY_ARROW_ROUNDED,
        project_default="treino_yolo_caixa",
        pickers=[],
        bottom_controls=[
            ft.Row(
                controls=[chk_default_dataset],
                alignment=ft.MainAxisAlignment.START,
            ),
            dataset_picker_wrapper,
            ft.Row(controls=[dd_base_model]),
            ft.Row(controls=[tf_epochs]),
            ft.Row(controls=[tf_imgsz]),
            ft.Row(controls=[tf_batch]),
            ft.Row(
                controls=[chk_activate_metrics],
                alignment=ft.MainAxisAlignment.START,
            ),
        ],
        get_params_with_project=lambda proj: TrainingParams(
            project_name=proj,
            use_default_dataset=bool(chk_default_dataset.value),
            base_model=dd_base_model.value or "yolov8n.pt",
            epochs_str=tf_epochs.value or "50",
            imgsz_str=tf_imgsz.value or "640",
            batch_str=tf_batch.value or "16",
            activate_in_metrics=bool(chk_activate_metrics.value),
        ),
    )
