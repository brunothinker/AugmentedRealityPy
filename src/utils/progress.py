from dataclasses import dataclass


@dataclass(frozen=True)
class ProgressInfo:
    """Representa o estado instantâneo de progresso de uma tarefa em lote.

    Attributes:
        current: Índice do item atual processado.
        total: Quantidade total de itens a processar.
        current_item: Nome ou descrição do item em processamento.
        elapsed_seconds: Tempo decorrido desde o início da tarefa, em segundos.
        eta_seconds: Tempo restante estimado em segundos, ou None se indisponível.
    """

    current: int
    total: int
    current_item: str
    elapsed_seconds: float
    eta_seconds: float | None

    @property
    def fraction(self) -> float:
        """Calcula o progresso normalizado entre 0.0 e 1.0.

        Returns:
            Fração concluída da tarefa.
        """
        return self.current / self.total if self.total > 0 else 0.0

    @property
    def percentage(self) -> float:
        """Calcula o progresso percentual entre 0.0 e 100.0.

        Returns:
            Percentual concluído arredondado para uma casa decimal.
        """
        return round(self.fraction * 100, 1)
