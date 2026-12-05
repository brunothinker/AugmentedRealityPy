"""Orquestrador do pipeline de processamento em lote de imagens."""

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from src.image_processing.bilateral_filter import apply_bilateral_filter
from src.image_processing.clahe import apply_clahe
from src.image_processing.gamma_correction import apply_gamma_correction
from src.image_processing.grayscale import apply_grayscale
from src.image_processing.unsharp_mask import apply_unsharp_mask
from src.image_processing.utils.image_io import atomic_write_image, collect_images
from src.image_processing.utils.manifest import save_processing_manifest

FilterFunc = Callable[..., np.ndarray]

FILTER_REGISTRY: dict[str, tuple[str, FilterFunc, dict[str, Any]]] = {
    "bilateral": (
        "Filtro Bilateral (Redução de Ruído)",
        apply_bilateral_filter,
        {"diameter": 5, "sigma_color": 50.0, "sigma_space": 50.0},
    ),
    "clahe": (
        "CLAHE (Contraste Adaptativo LAB)",
        apply_clahe,
        {"clip_limit": 2.0, "tile_grid_size": 8},
    ),
    "gamma": (
        "Correção Gama (Exposição)",
        apply_gamma_correction,
        {"gamma": 1.2},
    ),
    "unsharp_mask": (
        "Unsharp Mask (Nitidez)",
        apply_unsharp_mask,
        {"sigma": 1.0, "amount": 0.6},
    ),
    "grayscale": (
        "Escala de Cinza (3 Canais)",
        apply_grayscale,
        {},
    ),
}


@dataclass(frozen=True)
class ProcessingStep:
    """Define uma etapa de processamento e seus parâmetros."""

    name: str
    params: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ProcessingResult:
    """Resumo retornado ao final da execução em lote."""

    input_dir: Path
    output_dir: Path
    processed_count: int
    manifest_path: Path
    elapsed_seconds: float


def build_output_dir(
    input_dir: Path,
    base_output_dir: Path,
    step_names: list[str],
) -> Path:
    """Gera o caminho final '<nome_origem>_<filtro1>_<filtro2>' dentro de base_output_dir."""
    suffix = "_".join(step_names)
    return base_output_dir / f"{input_dir.name}_{suffix}"


def run_image_processing(
    input_dir: str | Path,
    output_dir: str | Path,
    steps: list[str | ProcessingStep],
    progress_callback: Callable[[int, int, str], None] | None = None,
) -> ProcessingResult:
    """Executa a sequência de filtros sobre todas as imagens de input_dir e salva em output_dir."""
    if not steps:
        raise ValueError("Selecione pelo menos um processamento para executar.")

    in_path = Path(input_dir)
    base_out_path = Path(output_dir)

    resolved_steps: list[tuple[str, FilterFunc, dict[str, Any]]] = []
    manifest_steps: list[dict[str, Any]] = []

    for order, item in enumerate(steps, start=1):
        step = ProcessingStep(name=item) if isinstance(item, str) else item
        if step.name not in FILTER_REGISTRY:
            raise KeyError(f"Filtro desconhecido: '{step.name}'")

        label, func, default_params = FILTER_REGISTRY[step.name]
        merged_params = {**default_params, **step.params}
        resolved_steps.append((step.name, func, merged_params))
        manifest_steps.append(
            {
                "order": order,
                "name": step.name,
                "label": label,
                "params": merged_params,
            }
        )

    step_names = [name for name, _, _ in resolved_steps]
    out_path = build_output_dir(in_path, base_out_path, step_names)

    if in_path.resolve() == out_path.resolve():
        raise ValueError("A pasta de saída deve ser diferente da pasta de entrada.")

    images = collect_images(in_path)
    if not images:
        raise FileNotFoundError(f"Nenhuma imagem encontrada em: {in_path}")

    start_time = time.perf_counter()
    total = len(images)

    for idx, img_path in enumerate(images, start=1):
        image = cv2.imread(str(img_path), cv2.IMREAD_COLOR)
        if image is None:
            raise RuntimeError(f"Não foi possível ler a imagem: {img_path}")

        for _, func, params in resolved_steps:
            image = func(image, **params)

        relative_path = img_path.relative_to(in_path)
        atomic_write_image(out_path / relative_path, image)

        if progress_callback is not None:
            progress_callback(idx, total, str(relative_path))

    elapsed = time.perf_counter() - start_time
    manifest_path = save_processing_manifest(
        output_dir=out_path,
        input_dir=in_path,
        steps=manifest_steps,
        total_images=total,
        elapsed_seconds=elapsed,
    )

    return ProcessingResult(
        input_dir=in_path,
        output_dir=out_path,
        processed_count=total,
        manifest_path=manifest_path,
        elapsed_seconds=elapsed,
    )
