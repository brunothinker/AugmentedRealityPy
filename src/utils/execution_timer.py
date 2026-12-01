import logging
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass


@dataclass
class ExecutionStats:
    """Armazena métricas de tempo e status de conclusão de uma operação.

    Attributes:
        action_name: Nome descritivo da operação monitorada.
        start_time: Timestamp monotônico de início (perf_counter).
        elapsed_seconds: Duração total da execução em segundos.
        success: Indica se a operação concluiu sem exceções.
    """

    action_name: str
    start_time: float = 0.0
    elapsed_seconds: float = 0.0
    success: bool = False


def format_duration(seconds: float) -> str:
    """Converte uma duração em segundos para uma string legível.

    Args:
        seconds: Tempo decorrido em segundos.

    Returns:
        String formatada em segundos, minutos ou horas (ex.: '1m 23.45s').
    """
    if seconds < 60:
        return f"{seconds:.2f}s"
    minutes, rem = divmod(seconds, 60)
    if minutes < 60:
        return f"{int(minutes)}m {rem:.2f}s"
    hours, minutes = divmod(minutes, 60)
    return f"{int(hours)}h {int(minutes)}m {rem:.1f}s"


@contextmanager
def track_execution(
    logger: logging.Logger,
    action_name: str,
) -> Iterator[ExecutionStats]:
    """Gerenciador de contexto que mede a duração de um bloco e registra início e fim no log.

    Args:
        logger: Instância de logger onde os eventos serão registrados.
        action_name: Nome da operação exibido nas mensagens de log.

    Yields:
        Instância de ExecutionStats atualizada ao término do bloco.
    """
    stats = ExecutionStats(action_name=action_name, start_time=time.perf_counter())
    logger.info(f"[INÍCIO] {action_name}")
    try:
        yield stats
        stats.success = True
    except InterruptedError:
        stats.elapsed_seconds = round(time.perf_counter() - stats.start_time, 3)
        logger.warning(
            f"[CANCELADO] {action_name} interrompido após {format_duration(stats.elapsed_seconds)}."
        )
        raise
    except Exception:
        stats.elapsed_seconds = round(time.perf_counter() - stats.start_time, 3)
        logger.exception(
            f"[FALHA] {action_name} falhou após {format_duration(stats.elapsed_seconds)}."
        )
        raise
    finally:
        if stats.elapsed_seconds == 0.0:
            stats.elapsed_seconds = round(time.perf_counter() - stats.start_time, 3)
        if stats.success:
            logger.info(
                f"[CONCLUÍDO] {action_name} finalizado em {format_duration(stats.elapsed_seconds)}."
            )
