import threading
from dataclasses import dataclass
from typing import Any

from src.training.yolo_trainer import (
    resolve_default_dataset_dir,
    resolve_default_training_runs_dir,
    run_yolo_training,
)
from ui.components.execution_dialog import ExecutionDialog
from ui.controllers.base_controller import BaseController, JobContext


@dataclass(frozen=True)
class TrainingParams:
    """Parâmetros coletados na tela de treinamento de detector YOLO."""

    project_name: str
    use_default_dataset: bool = True
    base_model: str = "yolov8n.pt"
    epochs_str: str = "50"
    imgsz_str: str = "640"
    batch_str: str = "16"
    activate_in_metrics: bool = True


class TrainingController(BaseController):
    """Controller responsável pelo treinamento de modelos YOLO customizados."""

    dialog_title = "Treinamento de Detector (YOLO)"
    running_msg = "Preparando dataset e iniciando treinamento YOLO..."
    success_msg = "✅ Treinamento YOLO concluído com sucesso!"
    fail_msg = "❌ Falha no treinamento do modelo YOLO."
    cancel_msg = "⚠️ Treinamento cancelado. Arquivos parciais removidos."

    def validate_and_prepare(
        self, ctx: JobContext, params: TrainingParams | str
    ) -> dict[str, Any] | None:
        if isinstance(params, str):
            params = TrainingParams(project_name=params)

        proj_name = self.validate_project_name(ctx.page, params.project_name)
        if not proj_name:
            return None

        if params.use_default_dataset:
            dataset_dir = resolve_default_dataset_dir()
            if not dataset_dir.is_dir():
                self.show_toast(
                    ctx.page,
                    f"Dataset padrão não encontrado em '{dataset_dir}'.",
                    True,
                )
                return None
        else:
            dataset_dir = self.validate_path_exists(
                ctx.page,
                ctx.selected_paths.get("training_dataset_dir"),
                "Selecione a pasta do dataset anotado (com data.yaml ou images/ + labels/)!",
            )
            if not dataset_dir:
                return None

        try:
            epochs = int(params.epochs_str.strip())
            if epochs < 1:
                raise ValueError
        except ValueError:
            self.show_toast(ctx.page, "Informe um número de épocas inteiro >= 1.", True)
            return None

        try:
            imgsz = int(params.imgsz_str.strip())
            if imgsz < 32:
                raise ValueError
        except ValueError:
            self.show_toast(ctx.page, "Informe uma resolução (imgsz) >= 32 (ex.: 640).", True)
            return None

        try:
            batch = int(params.batch_str.strip())
            if batch < 1:
                raise ValueError
        except ValueError:
            self.show_toast(ctx.page, "Informe um batch size inteiro >= 1 (ex.: 16).", True)
            return None

        base_model = params.base_model.strip() or "yolov8n.pt"
        out_dir = resolve_default_training_runs_dir() / proj_name

        return {
            "in_dir": dataset_dir,
            "dataset_dir": dataset_dir,
            "out_dir": out_dir,
            "project_name": proj_name,
            "base_model": base_model,
            "epochs": epochs,
            "imgsz": imgsz,
            "batch": batch,
            "activate_in_metrics": params.activate_in_metrics,
        }

    def run_engine(
        self,
        plan: dict[str, Any],
        dialog: ExecutionDialog | None,
        cancel_event: threading.Event,
    ) -> dict[str, Any]:
        progress_cb = self.make_batch_progress(dialog, cancel_event, "Treinando")
        return run_yolo_training(
            dataset_dir=plan["dataset_dir"],
            output_project_dir=plan["out_dir"],
            project_name=plan["project_name"],
            base_model=plan["base_model"],
            epochs=plan["epochs"],
            imgsz=plan["imgsz"],
            batch=plan["batch"],
            activate_in_metrics=plan["activate_in_metrics"],
            progress_callback=progress_cb,
            cancel_event=cancel_event,
        )
