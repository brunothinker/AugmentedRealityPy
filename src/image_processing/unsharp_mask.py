"""Realce de nitidez por Unsharp Masking."""

import cv2
import numpy as np


def apply_unsharp_mask(
    image_bgr: np.ndarray,
    sigma: float = 1.0,
    amount: float = 0.6,
) -> np.ndarray:
    """Aumenta o contraste local nas bordas para destacar detalhes e texturas."""
    blurred = cv2.GaussianBlur(image_bgr, ksize=(0, 0), sigmaX=float(sigma))
    sharpened = cv2.addWeighted(
        image_bgr,
        1.0 + float(amount),
        blurred,
        -float(amount),
        0.0,
    )
    return np.clip(sharpened, 0, 255).astype(np.uint8)