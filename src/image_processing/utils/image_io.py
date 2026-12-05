"""Funções de descoberta, leitura e escrita atômica de imagens."""

import os
import tempfile
from pathlib import Path

import cv2
import numpy as np

IMAGE_EXTENSIONS: tuple[str, ...] = (".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp")


def collect_images(input_dir: Path) -> list[Path]:
    """Retorna todas as imagens válidas ordenadas, preservando subpastas (ex.: esquerda/direita)."""
    if not input_dir.is_dir():
        raise FileNotFoundError(f"Diretório de entrada não encontrado: {input_dir}")

    images = [
        path
        for path in input_dir.rglob("*")
        if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS
    ]
    return sorted(images)


def atomic_write_image(output_path: Path, image_bgr: np.ndarray, jpeg_quality: int = 98) -> None:
    """Salva a imagem de forma atômica via arquivo temporário para evitar arquivos corrompidos."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    suffix = output_path.suffix.lower() or ".png"

    encode_params: list[int] = []
    if suffix in {".jpg", ".jpeg"}:
        encode_params = [int(cv2.IMWRITE_JPEG_QUALITY), jpeg_quality]
    elif suffix == ".png":
        encode_params = [int(cv2.IMWRITE_PNG_COMPRESSION), 3]

    ok, buffer = cv2.imencode(suffix, image_bgr, encode_params)
    if not ok:
        raise RuntimeError(f"Falha ao codificar imagem para escrita: {output_path}")

    fd, tmp_name = tempfile.mkstemp(dir=output_path.parent, suffix=suffix)
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(buffer.tobytes())
        tmp_path.replace(output_path)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise