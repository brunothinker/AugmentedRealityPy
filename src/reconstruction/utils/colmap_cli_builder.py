from pathlib import Path
from typing import Any


class ColmapCommandBuilder:
    """Constrói listas de argumentos seguras para chamadas CLI do COLMAP."""

    def __init__(self, colmap_executable: str = "colmap") -> None:
        """Inicializa o construtor de comandos CLI.

        Args:
            colmap_executable: Nome ou caminho do binário executável do COLMAP.
        """
        self.colmap_executable = colmap_executable

    def build(self, subcommand: str, options: dict[str, Any]) -> list[str]:
        """Monta a lista completa de argumentos para um subcomando do COLMAP.

        Args:
            subcommand: Nome do subcomando COLMAP (ex.: 'feature_extractor', 'mapper').
            options: Dicionário de pares chave-valor correspondentes às flags CLI.

        Returns:
            Lista de strings pronta para execução via subprocess.
        """
        cmd = [self.colmap_executable, subcommand]
        for key, value in options.items():
            if value is None:
                continue
            flag = f"--{key}"
            if isinstance(value, bool):
                cmd.extend([flag, "1" if value else "0"])
            elif isinstance(value, Path):
                cmd.extend([flag, str(value)])
            else:
                cmd.extend([flag, str(value)])
        return cmd
