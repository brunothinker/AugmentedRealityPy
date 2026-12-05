"""Módulo de pré-processamento e filtragem de imagens para reconstrução 3D."""

from src.image_processing.processor import (
    FILTER_REGISTRY,
    ProcessingResult,
    ProcessingStep,
    build_output_dir,
    run_image_processing,
)

__all__ = [
    "FILTER_REGISTRY",
    "ProcessingResult",
    "ProcessingStep",
    "build_output_dir",
    "run_image_processing",
]
