import threading
from dataclasses import dataclass
from typing import Any

from src.acquisition.video_frame_extractor import extract_frames_from_video
from ui.components.execution_dialog import ExecutionDialog
from ui.controllers.base_controller import BaseController, JobContext


@dataclass(frozen=True)
class AcquisitionParams:
    """Parâmetros coletados na tela de extração de frames.

    Attributes:
        project_name: Nome da subpasta de saída do projeto.
        fps_str: Taxa de frames por segundo informada como texto.
    """

    project_name: str
    fps_str: str


class AcquisitionController(BaseController):
    """Controller responsável pela etapa de aquisição e extração de frames de vídeo."""

    dialog_title = "Decomposição Temporal de Vídeo"
    running_msg = "Extraindo frames..."
    success_msg = "✅ Extração concluída com sucesso!"
    fail_msg = "❌ Falha na extração dos frames."
    cancel_msg = "⚠️ Processamento cancelado. Arquivos parciais removidos."

    def validate_and_prepare(
        self, ctx: JobContext, params: AcquisitionParams
    ) -> dict[str, Any] | None:
        """Valida FPS, vídeo de origem, nome do projeto e pasta de destino.

        Args:
            ctx: Contexto da interface contendo os caminhos selecionados.
            params: Parâmetros preenchidos pelo usuário no formulário.

        Returns:
            Plano de execução com video_path, out_dir e fps, ou None se inválido.
        """
        try:
            fps = int(params.fps_str)
            if fps <= 0:
                raise ValueError
        except ValueError:
            self.show_toast(
                ctx.page, "O FPS deve ser um número inteiro positivo!", True
            )
            return None

        video_path = self.validate_path_exists(
            ctx.page,
            ctx.selected_paths.get("video"),
            "Selecione um arquivo de vídeo válido!",
        )
        if not video_path:
            return None

        proj_name = self.validate_project_name(ctx.page, params.project_name)
        if not proj_name:
            return None

        out_dir = self.validate_required_output_dir(
            ctx.page,
            ctx.selected_paths.get("output_dir"),
            folder_name=proj_name,
        )
        if not out_dir:
            return None

        return {
            "video_path": video_path,
            "out_dir": out_dir,
            "fps": fps,
        }

    def run_engine(
        self,
        plan: dict[str, Any],
        dialog: ExecutionDialog | None,
        cancel_event: threading.Event,
    ) -> dict[str, Any]:
        """Aciona o extrator de frames em segundo plano.

        Args:
            plan: Dicionário com video_path, out_dir e fps validados.
            dialog: Diálogo modal de acompanhamento de progresso.
            cancel_event: Evento de threading para cancelamento.

        Returns:
            Dicionário com estatísticas da extração retornadas por extract_frames_from_video.
        """
        progress_cb = self.make_batch_progress(dialog, cancel_event, "Extraindo")
        return extract_frames_from_video(
            video_path=plan["video_path"],
            output_dir=plan["out_dir"],
            fps_target=float(plan["fps"]),
            progress_callback=progress_cb,
            cancel_event=cancel_event,
        )
