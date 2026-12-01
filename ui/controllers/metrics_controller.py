import threading
from dataclasses import dataclass
from typing import Any

from src.metrics.evaluator import resolve_default_yolo_weights, run_metrics
from ui.components.execution_dialog import ExecutionDialog
from ui.controllers.base_controller import BaseController, JobContext


@dataclass(frozen=True)
class MetricsEvaluationParams:
    """Parâmetros coletados na tela de avaliação de métricas 3D -> 2D.

    Attributes:
        project_name: Nome da subpasta de saída onde os relatórios serão salvos.
        solid_object: Indica se deve ignorar a busca por buracos internos na máscara.
    """

    project_name: str
    solid_object: bool = False


class MetricsController(BaseController):
    """Controller responsável pela execução das métricas de qualidade da projeção 3D."""

    dialog_title = "Avaliação de Métricas (3D → 2D)"
    running_msg = "Iniciando avaliação de qualidade da projeção..."
    success_msg = "✅ Avaliação de métricas concluída com sucesso!"
    fail_msg = "❌ Falha na avaliação de métricas."
    cancel_msg = "⚠️ Avaliação cancelada. Pasta de saída removida."

    def validate_and_prepare(
        self, ctx: JobContext, params: MetricsEvaluationParams | str
    ) -> dict[str, Any] | None:
        """Valida pastas de projeção, fotos reais, destino e pesos do YOLO.

        Args:
            ctx: Contexto da interface contendo os caminhos selecionados.
            params: Parâmetros informados no formulário de métricas.

        Returns:
            Plano de execução com projection_dir, real_dir, out_dir e solid_object,
            ou None se alguma validação falhar.
        """
        if isinstance(params, str):
            raw_name = params
            solid_object = False
        else:
            raw_name = params.project_name
            solid_object = params.solid_object

        proj_name = self.validate_project_name(ctx.page, raw_name)
        if not proj_name:
            return None

        projection_dir = self.validate_path_exists(
            ctx.page,
            ctx.selected_paths.get("metrics_projection_dir"),
            "Selecione a pasta onde está o objeto projetado!",
        )
        if not projection_dir:
            return None

        real_dir = self.validate_path_exists(
            ctx.page,
            ctx.selected_paths.get("metrics_real_dir"),
            "Selecione a pasta com as fotos reais de referência (Ground Truth)!",
        )
        if not real_dir:
            return None

        default_weights = resolve_default_yolo_weights()
        if not default_weights.is_file():
            self.show_toast(
                ctx.page,
                f"Pesos do YOLO não encontrados em '{default_weights}'.",
                True,
            )
            return None

        out_dir = self.validate_required_output_dir(
            ctx.page,
            ctx.selected_paths.get("metrics_out"),
            folder_name=proj_name,
        )
        if not out_dir:
            return None

        return {
            "in_dir": projection_dir,
            "projection_dir": projection_dir,
            "real_dir": real_dir,
            "out_dir": out_dir,
            "solid_object": solid_object,
        }

    def run_engine(
        self,
        plan: dict[str, Any],
        dialog: ExecutionDialog | None,
        cancel_event: threading.Event,
    ) -> dict[str, Any]:
        """Executa todas as métricas de avaliação em segundo plano.

        Args:
            plan: Dicionário validado por validate_and_prepare.
            dialog: Diálogo modal de acompanhamento de progresso e logs.
            cancel_event: Evento de threading monitorado para cancelamento.

        Returns:
            Dicionário com métricas consolidadas e caminhos dos relatórios gerados.
        """
        progress_cb = self.make_batch_progress(dialog, cancel_event, "Avaliando")
        return run_metrics(
            projection_dir=plan["projection_dir"],
            real_dir=plan["real_dir"],
            output_project_dir=plan["out_dir"],
            solid_object=plan["solid_object"],
            progress_callback=progress_cb,
            cancel_event=cancel_event,
        )
