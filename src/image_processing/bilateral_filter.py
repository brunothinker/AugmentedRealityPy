"""Filtragem bilateral para redução de ruído preservando bordas."""

import cv2
import numpy as np


def apply_bilateral_filter(
    image_bgr: np.ndarray,
    diameter: int = 5,
    sigma_color: float = 50.0,
    sigma_space: float = 50.0,
) -> np.ndarray:
    """Suaviza regiões homogêneas sem borrar contornos e arestas."""
    return cv2.bilateralFilter(
        image_bgr,
        d=int(diameter),
        sigmaColor=float(sigma_color),
        sigmaSpace=float(sigma_space),
    )