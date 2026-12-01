import logging
import subprocess
import threading
import time
from collections.abc import Callable

logger = logging.getLogger(__name__)


def run_colmap_command(
    command: list[str],
    status_prefix: str = "",
    progress_callback: Callable[[float | None, str], None] | None = None,
    cancel_event: threading.Event | None = None,
) -> None:
    """Executa um subprocesso COLMAP com monitoramento de saída e suporte a cancelamento.

    Args:
        command: Lista de argumentos do comando CLI a ser executado.
        status_prefix: Prefixo exibido nas mensagens de progresso da interface.
        progress_callback: Função opcional para atualizar o status durante o processamento.
        cancel_event: Evento de threading monitorado para encerrar o processo imediatamente.

    Raises:
        InterruptedError: Se cancel_event for acionado durante a execução.
        RuntimeError: Se o processo COLMAP encerrar com código de retorno diferente de zero.
    """
    process = subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
    )

    tail_lines: list[str] = []

    def _drain_output() -> None:
        if process.stdout is None:
            return
        for raw_line in process.stdout:
            line = raw_line.strip()
            if not line:
                continue
            tail_lines.append(line)
            if len(tail_lines) > 25:
                tail_lines.pop(0)
            logger.debug(f"[COLMAP] {line}")
            if progress_callback and any(
                tag in line
                for tag in (
                    "Processing",
                    "Registering",
                    "Matching",
                    "Meshing",
                    "Fusing",
                )
            ):
                progress_callback(None, f"{status_prefix} | {line[:90]}")

    reader_thread = threading.Thread(target=_drain_output, daemon=True)
    reader_thread.start()

    try:
        while process.poll() is None:
            if cancel_event and cancel_event.is_set():
                logger.warning(
                    "Sinal de cancelamento recebido. Encerrando processo COLMAP..."
                )
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                raise InterruptedError("CANCELLED_BY_USER")
            time.sleep(0.2)
    finally:
        reader_thread.join(timeout=2)

    if process.returncode != 0:
        details = "\n".join(tail_lines[-10:])
        raise RuntimeError(
            f"COLMAP falhou (código {process.returncode}) no comando: {' '.join(command[:3])}\n{details}"
        )
