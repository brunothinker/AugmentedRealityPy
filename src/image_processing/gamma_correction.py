"""Correção gama para ajuste não-linear de exposição."""

import cv2
import numpy as np


def apply_gamma_correction(
    image_bgr: np.ndarray,
    gamma: float = 1.2,
) -> np.ndarray:
    """Ajusta a luminância global usando Look-Up Table (LUT). Gamma > 1 clareia sombras."""
    if gamma <= 0:
        raise ValueError("O valor de gamma deve ser estritamente positivo.")

    inv_gamma = 1.0 / float(gamma)
    lut = np.array(
        [((idx / 255.0) ** inv_gamma) * 255.0 for idx in range(256)],
        dtype=np.uint8,
    )
    return cv2.LUT(image_bgr, lut)