"""Conversão para escala de cinza mantendo 3 canais BGR."""

import cv2
import numpy as np


def apply_grayscale(image_bgr: np.ndarray) -> np.ndarray:
    """Converte para tons de cinza e replica em 3 canais para compatibilidade com COLMAP."""
    gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
    return cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)