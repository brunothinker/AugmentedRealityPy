import inspect
import logging
import sys
from collections.abc import Callable
from typing import Any

import flet as ft

from ui.theme import (
    COLOR_CARD_BG,
    COLOR_ERROR,
    COLOR_PRIMARY,
    COLOR_SUBTEXT,
    COLOR_SUCCESS,
    COLOR_TEXT,
    COLOR_WARNING,
)


def schedule_on_page(page: ft.Page, fn: Callable[[], None]) -> None:
    """Agenda uma atualização de interface de forma segura na thread principal do Flet.

    Args:
        page: Instância ativa da página Flet.
        fn: Função sem argumentos que realiza alterações nos controles da UI.
    """
    run_task = getattr(page, "run_task", None)
    if callable(run_task):

        async def _runner() -> None:
            fn()

        res = run_task(_runner)
        if not hasattr(res, "done") and not inspect.isawaitable(res):
            fn()
        return
    fn()


class _DialogLogHandler(logging.Handler):
    """Encaminha registros de logging dos módulos src.* para o diálogo de execução."""

    def __init__(self, append_func: Callable[[str], None]) -> None:
        """Inicializa o handler de logs.

        Args:
            append_func: Callback responsável por anexar texto ao painel de logs do diálogo.
        """
        super().__init__(level=logging.INFO)
        self.append_func = append_func
        self.setFormatter(logging.Formatter("[%(levelname)s] %(message)s"))

    def emit(self, record: logging.LogRecord) -> None:
        """Formata o registro de log e o envia para o painel de saída.

        Args:
            record: Registro emitido pelo módulo logging.
        """
        try:
            msg = self.format(record) + "\n"
            self.append_func(msg)
        except Exception:  # noqa: BLE001
            self.handleError(record)


class TextRedirector:
    """Captura logs de src.* e saídas de stdout/stderr para exibição em tempo real."""

    def __init__(self, append_func: Callable[[str], None]) -> None:
        """Inicializa o redirecionador de saída.

        Args:
            append_func: Callback responsável por anexar texto ao componente de log.
        """
        self.append_func = append_func
        self.original_stdout = sys.stdout
        self.original_stderr = sys.stderr
        self._log_handler = _DialogLogHandler(append_func)
        self._attached = False

    def write(self, message: str) -> None:
        """Escreve uma mensagem no painel de log e mantém a saída no terminal original.

        Args:
            message: Texto enviado para stdout ou stderr.
        """
        if message:
            self.append_func(message)
            if self.original_stdout is not None:
                self.original_stdout.write(message)

    def flush(self) -> None:
        """Descarrega o buffer da saída padrão original."""
        if self.original_stdout is not None:
            self.original_stdout.flush()

    def start(self) -> None:
        """Ativa a captura de logs e redirecionamento de stdout/stderr."""
        if self._attached:
            return
        self._attached = True
        src_logger = logging.getLogger("src")
        src_logger.setLevel(logging.INFO)
        src_logger.addHandler(self._log_handler)
        sys.stdout = self
        sys.stderr = self

    def stop(self) -> None:
        """Restaura stdout/stderr originais e remove o handler de logging."""
        if not self._attached:
            return
        self._attached = False
        logging.getLogger("src").removeHandler(self._log_handler)
        sys.stdout = self.original_stdout
        sys.stderr = self.original_stderr


class ExecutionDialog:
    """Diálogo modal para acompanhamento de progresso, logs em tempo real e cancelamento."""

    def __init__(
        self,
        page: ft.Page,
        title: str = "Processando...",
        on_cancel: Callable[[], None] | None = None,
    ) -> None:
        """Inicializa os componentes visuais do diálogo de execução.

        Args:
            page: Instância ativa da página Flet.
            title: Título exibido no topo do diálogo.
            on_cancel: Callback opcional acionado quando o usuário confirma o cancelamento.
        """
        self.page = page
        self.on_cancel = on_cancel
        self.is_finished = False
        self._confirm_dialog: ft.AlertDialog | None = None

        self.icon_header = ft.Icon(ft.Icons.SETTINGS_SUGGEST, color=COLOR_PRIMARY)
        self.lbl_title = ft.Text(
            title, size=18, weight=ft.FontWeight.BOLD, color=COLOR_TEXT
        )
        self.status_text = ft.Text(
            "Iniciando processo...", italic=True, size=13, color=COLOR_SUBTEXT
        )
        self.progress_bar = ft.ProgressBar(value=0.0, color=COLOR_PRIMARY, height=8)

        self.log_text = ft.Text(
            "",
            size=11,
            selectable=True,
            color=COLOR_SUBTEXT,
            font_family="monospace",
        )
        self.log_container = ft.Container(
            content=ft.Column(
                [self.log_text], scroll=ft.ScrollMode.ALWAYS, auto_scroll=True
            ),
            bgcolor=COLOR_CARD_BG,
            padding=10,
            border_radius=6,
            height=160,
            visible=True,
        )

        self.btn_toggle_log = ft.TextButton(
            content="Ocultar Logs",
            icon=ft.Icons.TERMINAL,
            on_click=self._toggle_logs,
        )

        self.btn_action = ft.OutlinedButton(
            content="Cancelar",
            icon=ft.Icons.CANCEL,
            icon_color=COLOR_ERROR,
            on_click=self._handle_action,
        )

        self.redirector = TextRedirector(self._append_log)

        self.dialog = ft.AlertDialog(
            modal=True,
            title=ft.Row([self.icon_header, self.lbl_title]),
            content=ft.Container(
                content=ft.Column(
                    [
                        self.status_text,
                        ft.Container(height=5),
                        self.progress_bar,
                        ft.Container(height=10),
                        self.btn_toggle_log,
                        self.log_container,
                    ],
                    tight=True,
                    spacing=5,
                ),
                width=520,
            ),
            actions=[self.btn_action],
            actions_alignment=ft.MainAxisAlignment.END,
        )

    def _append_log(self, text: str) -> None:
        def _apply() -> None:
            self.log_text.value = (self.log_text.value or "") + text
            try:
                if self.log_text.page:
                    self.log_text.update()
            except RuntimeError:
                pass

        schedule_on_page(self.page, _apply)

    def _toggle_logs(self, _: Any) -> None:
        self.log_container.visible = not self.log_container.visible
        self.btn_toggle_log.content = (
            "Exibir Logs" if not self.log_container.visible else "Ocultar Logs"
        )
        self.dialog.update()

    def _handle_action(self, _: Any) -> None:
        if self.is_finished:
            self.close()
        else:
            self._confirm_cancel()

    def _confirm_cancel(self) -> None:
        confirm_dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text("Confirmar Cancelamento"),
            content=ft.Text(
                "Tem certeza de que deseja interromper o processamento atual?"
            ),
            actions=[
                ft.TextButton(
                    content="Não",
                    on_click=lambda _: self._close_confirm(confirm_dialog),
                ),
                ft.Button(
                    content="Sim, Cancelar",
                    bgcolor=COLOR_ERROR,
                    color=COLOR_TEXT,
                    on_click=lambda _: self._execute_cancel(confirm_dialog),
                ),
            ],
            actions_alignment=ft.MainAxisAlignment.END,
        )
        self._confirm_dialog = confirm_dialog
        self.page.show_dialog(confirm_dialog)

    def _close_confirm(self, confirm_dialog: ft.AlertDialog) -> None:
        confirm_dialog.open = False
        self.page.pop_dialog()
        self._confirm_dialog = None
        self.page.update()

    def _execute_cancel(self, confirm_dialog: ft.AlertDialog) -> None:
        confirm_dialog.open = False
        self.page.pop_dialog()
        self._confirm_dialog = None
        self.status_text.value = "Cancelando operação..."
        self.status_text.color = COLOR_WARNING
        self.page.update()
        if self.on_cancel:
            self.on_cancel()

    def show(self) -> None:
        """Inicia o redirecionamento de logs e exibe o diálogo na página."""
        self.redirector.start()
        self.page.show_dialog(self.dialog)

    def close(self) -> None:
        """Encerra a captura de logs e fecha o diálogo modal."""
        self.redirector.stop()
        if self._confirm_dialog is not None:
            self._confirm_dialog.open = False
            self.page.pop_dialog()
            self._confirm_dialog = None
        self.dialog.open = False
        self.page.pop_dialog()
        self.page.update()

    def update_progress(self, val: float | None, msg: str = "") -> None:
        """Atualiza o valor da barra de progresso e a mensagem de status.

        Args:
            val: Progresso entre 0.0 e 1.0, ou None para modo indeterminado.
            msg: Texto descritivo da etapa atual.
        """

        def _apply() -> None:
            self.progress_bar.value = val
            if msg:
                self.status_text.value = msg
            try:
                if self.dialog.page:
                    self.dialog.update()
            except RuntimeError:
                pass

        schedule_on_page(self.page, _apply)

    def set_finished(
        self,
        success: bool = True,
        message: str = "Processamento Concluído!",
    ) -> None:
        """Marca o diálogo como finalizado e habilita o botão de fechamento.

        Args:
            success: Indica se a execução foi bem-sucedida (True) ou falhou/cancelou (False).
            message: Mensagem final exibida ao usuário.
        """

        def _apply() -> None:
            self.redirector.stop()
            if self._confirm_dialog is not None:
                self._confirm_dialog.open = False
                self.page.pop_dialog()
                self._confirm_dialog = None

            self.is_finished = True
            self.progress_bar.value = 1.0
            self.status_text.value = message
            self.status_text.color = COLOR_SUBTEXT

            if success:
                self.icon_header.icon = ft.Icons.CHECK_CIRCLE
                self.icon_header.color = COLOR_SUCCESS
                self.progress_bar.color = COLOR_SUCCESS
            else:
                self.icon_header.icon = ft.Icons.ERROR
                self.icon_header.color = COLOR_ERROR
                self.progress_bar.color = COLOR_ERROR

            self.btn_action.content = "Concluir"
            self.btn_action.icon = ft.Icons.CHECK
            self.btn_action.icon_color = COLOR_SUCCESS
            self.page.update()

        schedule_on_page(self.page, _apply)
