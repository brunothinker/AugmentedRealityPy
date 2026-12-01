import threading
from typing import Any

from src.projection.synthetic_view_renderer import render_synthetic_views
from src.projection.utils.colmap_binary_reader import (
    resolve_reconstruction_mesh,
    resolve_sparse_model_dir,
)
from ui.components.execution_dialog import ExecutionDialog
from ui.controllers.base_controller import BaseController, JobContext


class ProjectionController(BaseController):
    """Controller responsável pela renderização off-screen de vistas sintéticas 3D."""

    dialog_title = "Projeção de Vistas Sintéticas"
    running_msg = "Renderizando vistas sintéticas..."
    success_msg = "✅ Projeções geradas e organizadas com sucesso!"
    fail_msg = "❌ Falha no processo de projeção."

    def validate_and_prepare(
        self, ctx: JobContext, params: str
    ) -> dict[str, Any] | None:
        """Valida o nome do projeto, os binários esparsos, a malha 3D e a pasta de saída.

        Args:
            ctx: Contexto da interface com os caminhos selecionados.
            params: Nome da pasta de saída informada pelo usuário.

        Returns:
            Plano de execução com reconstruction_dir e out_dir, ou None se inválido.
        """
        folder_name = self.validate_project_name(ctx.page, params)
        if not folder_name:
            return None

        reconstruction_dir = self.validate_path_exists(
            ctx.page,
            ctx.selected_paths.get("reconstruction_dir"),
            "Selecione a pasta raiz da reconstrução 3D!",
        )
        if not reconstruction_dir:
            return None

        try:
            resolve_sparse_model_dir(reconstruction_dir)
            resolve_reconstruction_mesh(reconstruction_dir)
        except FileNotFoundError as exc:
            self.show_toast(ctx.page, str(exc), True)
            return None

        output_dir = self.validate_required_output_dir(
            ctx.page,
            ctx.selected_paths.get("projection_out"),
            folder_name=folder_name,
        )
        if not output_dir:
            return None

        return {
            "reconstruction_dir": reconstruction_dir,
            "out_dir": output_dir,
        }

    def run_engine(
        self,
        plan: dict[str, Any],
        dialog: ExecutionDialog | None,
        cancel_event: threading.Event,
    ) -> dict[str, Any]:
        """Executa o renderizador sintético em segundo plano.

        Args:
            plan: Dicionário com reconstruction_dir e out_dir validados.
            dialog: Diálogo modal de acompanhamento de progresso.
            cancel_event: Evento de threading para cancelamento.

        Returns:
            Dicionário com resultados da renderização retornados por render_synthetic_views.
        """
        progress_cb = self.make_batch_progress(dialog, cancel_event, "Renderizando")
        return render_synthetic_views(
            reconstruction_dir=plan["reconstruction_dir"],
            output_dir=plan["out_dir"],
            progress_callback=progress_cb,
            cancel_event=cancel_event,
        )
