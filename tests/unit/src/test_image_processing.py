from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np
import pytest

from src.image_processing import (
    FILTER_REGISTRY,
    ProcessingStep,
    build_output_dir,
    run_image_processing,
)
from src.image_processing.bilateral_filter import apply_bilateral_filter
from src.image_processing.clahe import apply_clahe
from src.image_processing.gamma_correction import apply_gamma_correction
from src.image_processing.grayscale import apply_grayscale
from src.image_processing.unsharp_mask import apply_unsharp_mask


def _sample_bgr(size: tuple[int, int] = (48, 64)) -> np.ndarray:
    h, w = size
    img = np.zeros((h, w, 3), dtype=np.uint8)
    img[:, : w // 2] = (40, 90, 180)
    img[:, w // 2 :] = (200, 160, 80)
    cv2.rectangle(img, (12, 10), (50, 38), (255, 255, 255), 2)
    return img


def test_individual_filters_preserve_shape_and_dtype() -> None:
    img = _sample_bgr()
    assert set(FILTER_REGISTRY.keys()) == {
        "bilateral",
        "clahe",
        "gamma",
        "unsharp_mask",
        "grayscale",
    }

    for fn in (
        apply_bilateral_filter,
        apply_clahe,
        apply_gamma_correction,
        apply_unsharp_mask,
        apply_grayscale,
    ):
        out = fn(img)
        assert out.shape == img.shape
        assert out.dtype == np.uint8

    gray_3ch = apply_grayscale(img)
    assert np.array_equal(gray_3ch[:, :, 0], gray_3ch[:, :, 1])
    assert np.array_equal(gray_3ch[:, :, 1], gray_3ch[:, :, 2])

    with pytest.raises(ValueError):
        apply_gamma_correction(img, gamma=0.0)


def test_build_output_dir_and_batch_pipeline(tmp_path: Path) -> None:
    in_dir = tmp_path / "lote_caixa"
    (in_dir / "esquerda").mkdir(parents=True)
    (in_dir / "direita").mkdir(parents=True)
    cv2.imwrite(str(in_dir / "esquerda" / "img_01.jpg"), _sample_bgr())
    cv2.imwrite(str(in_dir / "direita" / "img_02.png"), _sample_bgr())

    expected_out = build_output_dir(in_dir, tmp_path, ["clahe", "unsharp_mask"])
    assert expected_out == tmp_path / "lote_caixa_clahe_unsharp_mask"

    progress_calls: list[tuple[int, int, str]] = []
    result = run_image_processing(
        input_dir=in_dir,
        output_dir=tmp_path,
        steps=[
            ProcessingStep("clahe", {"clip_limit": 2.5}),
            "unsharp_mask",
        ],
        progress_callback=lambda cur, tot, rel: progress_calls.append((cur, tot, rel)),
    )

    assert result.processed_count == 2
    assert result.output_dir == expected_out
    assert (expected_out / "esquerda" / "img_01.jpg").is_file()
    assert (expected_out / "direita" / "img_02.png").is_file()
    assert len(progress_calls) == 2

    manifest = json.loads(result.manifest_path.read_text(encoding="utf-8"))
    assert manifest["total_images"] == 2
    assert [s["name"] for s in manifest["pipeline_steps"]] == [
        "clahe",
        "unsharp_mask",
    ]
    assert manifest["pipeline_steps"][0]["params"]["clip_limit"] == 2.5


def test_run_image_processing_validation_errors(tmp_path: Path) -> None:
    empty_dir = tmp_path / "vazia"
    empty_dir.mkdir()

    with pytest.raises(ValueError):
        run_image_processing(empty_dir, tmp_path, [])

    with pytest.raises(KeyError):
        run_image_processing(empty_dir, tmp_path, ["filtro_inexistente"])

    with pytest.raises(FileNotFoundError):
        run_image_processing(empty_dir, tmp_path, ["grayscale"])
