import threading
from dataclasses import dataclass
from typing import Any

from src.image_processing.processor import (
    FILTER_REGISTRY,
    build_output_dir,
    run_image_processing,
)
from ui.components.execution_dialog import ExecutionDialog
from ui.controllers.base_controller import BaseController, JobContext


@dataclass(frozen=True)
class ImageProcessingParams:
    """Parâmetros coletados na tela de processamento de imagens."""

    selected_filters: list[str]


class ImageProcessingController(BaseController):
    """Controller responsável pelo pré-processamento e filtragem de imagens."""

    dialog_title = "Processamento de Imagens"
    running_msg = "Iniciando processamento de imagens..."
    success_msg = "✅ Processamento de imagens concluído com sucesso!"
    fail_msg = "❌ Falha no processamento de imagens."
    cancel_msg = "⚠️ Processamento cancelado. Pasta de saída removida."

    def validate_and_prepare(
        self, ctx: JobContext, params: ImageProcessingParams
    ) -> dict[str, Any] | None:
        """Valida pastas de entrada/saída e os filtros selecionados."""
        in_dir = self.validate_path_exists(
            ctx.page,
            ctx.selected_paths.get("img_proc_input_dir"),
            "Selecione a pasta de origem com as imagens!",
        )
        if not in_dir:
            return None

        base_out_dir = self.validate_required_output_dir(
            ctx.page,
            ctx.selected_paths.get("img_proc_output_dir"),
            error_msg="Selecione a pasta de destino!",
        )
        if not base_out_dir:
            return None

        steps = [name for name in params.selected_filters if name in FILTER_REGISTRY]
        if not steps:
            self.show_toast(
                ctx.page,
                "Selecione pelo menos um processamento para aplicar!",
                True,
            )
            return None

        out_dir = build_output_dir(in_dir, base_out_dir, steps)
        if in_dir.resolve() == out_dir.resolve():
            self.show_toast(
                ctx.page,
                "A pasta de saída deve ser diferente da pasta de entrada!",
                True,
            )
            return None

        return {
            "in_dir": in_dir,
            "base_out_dir": base_out_dir,
            "out_dir": out_dir,
            "steps": steps,
        }

    def run_engine(
        self,
        plan: dict[str, Any],
        dialog: ExecutionDialog | None,
        cancel_event: threading.Event,
    ) -> dict[str, Any]:
        """Executa os filtros selecionados em lote mantendo a estrutura de subpastas."""

        def _on_progress(current: int, total: int, relative_path: str) -> None:
            if cancel_event.is_set():
                raise InterruptedError("CANCELLED_BY_USER")
            if dialog is not None:
                fraction = current / total if total > 0 else 0.0
                dialog.update_progress(
                    fraction,
                    f"Processando: {current}/{total} ({relative_path})",
                )

        result = run_image_processing(
            input_dir=plan["in_dir"],
            output_dir=plan["base_out_dir"],
            steps=plan["steps"],
            progress_callback=_on_progress,
        )
        return {
            "success": True,
            "processed_count": result.processed_count,
            "output_dir": str(result.output_dir),
            "manifest_path": str(result.manifest_path),
            "elapsed_seconds": result.elapsed_seconds,
        }
