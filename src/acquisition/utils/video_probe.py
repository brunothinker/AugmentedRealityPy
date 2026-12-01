from dataclasses import dataclass
from pathlib import Path

import cv2

from src.formats import SUPPORTED_VIDEO_EXTENSIONS


@dataclass(frozen=True)
class VideoMetadata:
    """Metadados técnicos extraídos de um arquivo de vídeo.

    Attributes:
        path: Caminho absoluto ou relativo do arquivo de vídeo.
        fps: Taxa de quadros por segundo registrada no container.
        total_frames: Número total de frames do vídeo.
        width: Largura dos frames em pixels.
        height: Altura dos frames em pixels.
    """

    path: Path
    fps: float
    total_frames: int
    width: int
    height: int

    @property
    def duration_seconds(self) -> float:
        """Calcula a duração total estimada do vídeo em segundos.

        Returns:
            Duração em segundos ou 0.0 caso o FPS seja inválido.
        """
        return self.total_frames / self.fps if self.fps > 0 else 0.0


def probe_video(video_path: Path) -> VideoMetadata:
    """Valida um arquivo de vídeo e extrai seus metadados via OpenCV.

    Args:
        video_path: Caminho para o arquivo de vídeo de entrada.

    Returns:
        Instância de VideoMetadata contendo FPS, contagem de frames e resolução.

    Raises:
        FileNotFoundError: Se o arquivo não existir no disco.
        ValueError: Se a extensão do arquivo não for suportada.
        RuntimeError: Se o OpenCV não conseguir abrir o stream de vídeo.
    """
    if not video_path.is_file():
        raise FileNotFoundError(f"Arquivo de vídeo não encontrado: '{video_path}'")

    if video_path.suffix.lower() not in SUPPORTED_VIDEO_EXTENSIONS:
        raise ValueError(f"Extensão de vídeo não suportada: '{video_path.suffix}'")

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"Não foi possível abrir o vídeo: '{video_path}'")

    try:
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        return VideoMetadata(
            path=video_path,
            fps=fps,
            total_frames=total_frames,
            width=width,
            height=height,
        )
    finally:
        cap.release()
