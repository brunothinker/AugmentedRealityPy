import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import flet as ft

from src.utils.cleanup import safe_cleanup_session
from src.utils.execution_timer import format_duration
from src.utils.progress import ProgressInfo
from ui.components.execution_dialog import ExecutionDialog, schedule_on_page
from ui.theme import COLOR_ERROR, COLOR_SUCCESS


class InterruptedException(Exception):
    """Exceção usada para sinalizar interrupção de pipelines via cancel_event."""


@dataclass(frozen=True)
class JobContext:
    """Contexto de interface repassado para validação e execução de uma tarefa.

    Attributes:
        page: Instância ativa da página Flet.
        selected_paths: Dicionário contendo os caminhos selecionados pelo usuário.
    """

    page: ft.Page
    selected_paths: dict[str, Any]


class BaseController:
    """Classe base para controllers seguindo o padrão Template Method."""

    dialog_title: str = "Processando..."
    running_msg: str = "Processando..."
    success_msg: str = "✅ Processamento concluído com sucesso!"
    fail_msg: str = "❌ Falha no processamento."
    cancel_msg: str = "⚠️ Processamento cancelado. Arquivos parciais removidos."
    use_execution_dialog: bool = True
    supports_cancel: bool = True
    cleanup_on_cancel: bool = True

    def __init__(self) -> None:
        """Inicializa o estado de controle de concorrência do controller."""
        self._lock = threading.Lock()
        self.is_processing: bool = False

    def validate_required_output_dir(
        self,
        page: ft.Page,
        selected_out: Path | None,
        folder_name: str | None = None,
        error_msg: str = "Selecione a pasta de destino!",
    ) -> Path | None:
        """Valida se o diretório de destino existe e compõe a subpasta do projeto.

        Args:
            page: Instância ativa da página Flet para exibição de notificações.
            selected_out: Diretório base escolhido pelo usuário.
            folder_name: Nome opcional da subpasta a ser criada dentro de selected_out.
            error_msg: Mensagem exibida caso o diretório base seja inválido.

        Returns:
            Caminho final do diretório de saída ou None em caso de erro.
        """
        if not selected_out or not selected_out.is_dir():
            self.show_toast(page, error_msg, True)
            return None
        return selected_out / folder_name if folder_name else selected_out

    @staticmethod
    def show_toast(page: ft.Page, message: str, is_error: bool = False) -> None:
        """Exibe uma notificação SnackBar na página de forma thread-safe.

        Args:
            page: Instância ativa da página Flet.
            message: Texto da notificação.
            is_error: Define a cor de destaque como erro (True) ou sucesso (False).
        """

        def _open() -> None:
            page.show_dialog(
                ft.SnackBar(
                    content=ft.Text(message, weight=ft.FontWeight.BOLD),
                    bgcolor=COLOR_ERROR if is_error else COLOR_SUCCESS,
                )
            )

        schedule_on_page(page, _open)

    def validate_project_name(self, page: ft.Page, project_name: str) -> str | None:
        """Valida e normaliza o nome do projeto informado pelo usuário.

        Args:
            page: Instância ativa da página Flet.
            project_name: Texto digitado no campo Nome do Projeto.

        Returns:
            Nome limpo sem espaços excedentes ou None se estiver vazio.
        """
        clean_name = project_name.strip()
        if not clean_name:
            self.show_toast(page, "Preencha o nome do projeto!", True)
            return None
        return clean_name

    def validate_path_exists(
        self,
        page: ft.Page,
        path: Path | None,
        error_msg: str,
    ) -> Path | None:
        """Verifica se um caminho foi selecionado e existe no sistema de arquivos.

        Args:
            page: Instância ativa da página Flet.
            path: Caminho a ser verificado.
            error_msg: Mensagem exibida caso o caminho não exista.

        Returns:
            O próprio Path validado ou None em caso de falha.
        """
        if not path or not path.exists():
            self.show_toast(page, error_msg, True)
            return None
        return path

    @staticmethod
    def make_batch_progress(
        dialog: ExecutionDialog | None,
        cancel_event: threading.Event | None,
        action_prefix: str = "",
    ) -> Callable[[ProgressInfo], None] | None:
        """Adapta callbacks de ProgressInfo da camada src/ para o ExecutionDialog.

        Args:
            dialog: Instância do diálogo de execução ou None.
            cancel_event: Evento monitorado para interromper o processamento.
            action_prefix: Prefixo textual exibido antes do contador de progresso.

        Returns:
            Função callback compatível com ProgressInfo ou None.
        """
        if dialog is None:
            return None

        def _on_progress(info: ProgressInfo) -> None:
            if cancel_event and cancel_event.is_set():
                raise InterruptedError("CANCELLED_BY_USER")
            eta_txt = (
                f" | ETA: {format_duration(info.eta_seconds)}"
                if info.eta_seconds
                else ""
            )
            prefix = f"{action_prefix}: " if action_prefix else ""
            status = (
                f"{prefix}{info.current}/{info.total} ({info.current_item}){eta_txt}"
            )
            dialog.update_progress(info.fraction, status)

        return _on_progress

    @staticmethod
    def make_checked_status_progress(
        update_progress: Callable[[float | None, str], None],
        cancel_event: threading.Event | None,
    ) -> Callable[[float | None, str], None]:
        """Envolve um callback de status com verificação de cancelamento.

        Args:
            update_progress: Função que atualiza progresso e mensagem na UI.
            cancel_event: Evento monitorado para abortar a execução.

        Returns:
            Callback de progresso protegido contra cancelamento.
        """

        def _progress(val: float | None, msg: str = "") -> None:
            if cancel_event and cancel_event.is_set():
                raise InterruptedError("CANCELLED_BY_USER")
            update_progress(val, msg)

        return _progress

    def validate_and_prepare(
        self, ctx: JobContext, params: Any
    ) -> dict[str, Any] | None:
        """Valida entradas na thread da UI e prepara o plano de execução.

        Args:
            ctx: Contexto contendo a página e os caminhos selecionados.
            params: Parâmetros específicos da ferramenta.

        Returns:
            Dicionário com os dados prontos para run_engine ou None se inválido.
        """
        raise NotImplementedError

    def run_engine(
        self,
        plan: dict[str, Any],
        dialog: ExecutionDialog | None,
        cancel_event: threading.Event,
    ) -> bool | dict[str, Any]:
        """Executa o processamento pesado em thread separada.

        Args:
            plan: Dicionário preparado por validate_and_prepare.
            dialog: Diálogo ativo de acompanhamento da execução.
            cancel_event: Evento de cancelamento acionado pela UI.

        Returns:
            Booleano ou dicionário de resultados retornado pelo motor em src/.
        """
        raise NotImplementedError

    def execute(self, ctx: JobContext, params: Any = None) -> None:
        """Valida os parâmetros, abre o diálogo de execução e inicia a thread de trabalho.

        Args:
            ctx: Contexto da página e caminhos selecionados.
            params: Parâmetros fornecidos pelo formulário da ferramenta.
        """
        with self._lock:
            if self.is_processing:
                self.show_toast(
                    ctx.page, "Já existe um processamento em andamento.", True
                )
                return
            self.is_processing = True

        plan = self.validate_and_prepare(ctx, params)
        if plan is None:
            with self._lock:
                self.is_processing = False
            return

        cancel_event = threading.Event()
        dialog: ExecutionDialog | None = None

        if self.use_execution_dialog:
            dialog = ExecutionDialog(
                page=ctx.page,
                title=self.dialog_title,
                on_cancel=cancel_event.set if self.supports_cancel else None,
            )
            dialog.show()
            dialog.update_progress(0.0, self.running_msg)

        out_dir: Path | None = plan.get("out_dir")
        in_dir: Path | None = plan.get("in_dir")

        def _worker() -> None:
            try:
                result = self.run_engine(plan, dialog, cancel_event)
                if cancel_event.is_set():
                    raise InterruptedError("CANCELLED_BY_USER")

                if isinstance(result, dict):
                    success = bool(result.get("success", False))
                    elapsed = result.get("elapsed_seconds")
                    time_suffix = (
                        f" ({format_duration(elapsed)})" if elapsed is not None else ""
                    )
                else:
                    success = bool(result)
                    time_suffix = ""

                final_msg = (
                    f"{self.success_msg}{time_suffix}" if success else self.fail_msg
                )
                if dialog is not None:
                    dialog.set_finished(success=success, message=final_msg)
                self.show_toast(ctx.page, final_msg, not success)

            except (InterruptedError, InterruptedException):
                if self.cleanup_on_cancel and isinstance(out_dir, Path):
                    safe_cleanup_session(out_dir, input_dir=in_dir)
                if dialog is not None:
                    dialog.set_finished(success=False, message=self.cancel_msg)
                self.show_toast(ctx.page, self.cancel_msg, True)
            except Exception as exc:  # noqa: BLE001
                err_msg = f"Erro inesperado: {exc}"
                if dialog is not None:
                    dialog.set_finished(success=False, message=err_msg)
                self.show_toast(ctx.page, err_msg, True)
            finally:
                with self._lock:
                    self.is_processing = False

        threading.Thread(target=_worker, daemon=True).start()
