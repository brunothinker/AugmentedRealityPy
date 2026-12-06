import logging
import multiprocessing as mp
import queue
import threading
from pathlib import Path
from typing import Any

from src.projection.synthetic_view_renderer import render_synthetic_views
from src.projection.utils.colmap_binary_reader import (
    resolve_reconstruction_mesh,
    resolve_sparse_model_dir,
)
from src.utils.progress import ProgressInfo
from ui.components.execution_dialog import ExecutionDialog
from ui.controllers.base_controller import BaseController, JobContext

logger = logging.getLogger("src.projection.controller")


class _QueueLogHandler(logging.Handler):
    """Encaminha registros de log do subprocesso para a fila de progresso."""

    def __init__(self, target_queue: mp.Queue) -> None:
        super().__init__()
        self._queue = target_queue

    def emit(self, record: logging.LogRecord) -> None:
        self._queue.put(("log", record.levelno, self.format(record)))


def _projection_subprocess_entry(
    reconstruction_dir: Path,
    output_dir: Path,
    progress_queue: mp.Queue,
    result_queue: mp.Queue,
) -> None:
    """Executa o renderizador PyVista em processo isolado encaminhando progresso e logs."""
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.INFO)
    handler = _QueueLogHandler(progress_queue)
    handler.setFormatter(logging.Formatter("%(message)s"))
    root_logger.addHandler(handler)

    def _on_progress(info: ProgressInfo) -> None:
        progress_queue.put(("progress", info))

    try:
        result = render_synthetic_views(
            reconstruction_dir=reconstruction_dir,
            output_dir=output_dir,
            progress_callback=_on_progress,
        )
        result_queue.put(("ok", result))
    except Exception as exc:  # noqa: BLE001
        result_queue.put(("error", str(exc)))
    finally:
        root_logger.removeHandler(handler)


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
        """Executa o renderizador sintético em subprocesso isolado.

        Args:
            plan: Dicionário com reconstruction_dir e out_dir validados.
            dialog: Diálogo modal de acompanhamento de progresso.
            cancel_event: Evento de threading para cancelamento.

        Returns:
            Dicionário com resultados da renderização retornados por render_synthetic_views.
        """
        ctx = mp.get_context("spawn")
        progress_queue: mp.Queue = ctx.Queue()
        result_queue: mp.Queue = ctx.Queue()
        progress_cb = self.make_batch_progress(dialog, cancel_event, "Renderizando")

        proc = ctx.Process(
            target=_projection_subprocess_entry,
            args=(
                plan["reconstruction_dir"],
                plan["out_dir"],
                progress_queue,
                result_queue,
            ),
            daemon=True,
        )
        proc.start()

        while proc.is_alive():
            if cancel_event.is_set():
                proc.terminate()
                proc.join(timeout=2)
                raise InterruptedError("CANCELLED_BY_USER")

            try:
                event = progress_queue.get(timeout=0.1)
                if event[0] == "progress" and progress_cb:
                    progress_cb(event[1])
                elif event[0] == "log":
                    logger.log(event[1], event[2])
            except queue.Empty:
                continue

        proc.join()

        while not progress_queue.empty():
            event = progress_queue.get_nowait()
            if event[0] == "progress" and progress_cb:
                progress_cb(event[1])
            elif event[0] == "log":
                logger.log(event[1], event[2])

        if result_queue.empty():
            raise RuntimeError(
                f"Subprocesso de renderização encerrado inesperadamente (código {proc.exitcode})."
            )

        status, payload = result_queue.get_nowait()
        if status == "error":
            raise RuntimeError(payload)
        return payload
