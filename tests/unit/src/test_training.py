from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np
import yaml

from src.training import (
    prepare_yolo_dataset,
    resolve_default_dataset_dir,
    run_yolo_training,
)


def _create_dummy_raw_dataset(root: Path, n_samples: int = 5) -> None:
    (root / "images").mkdir(parents=True)
    (root / "labels").mkdir(parents=True)
    (root / "classes.txt").write_text("meu_objeto\n", encoding="utf-8")
    img = np.zeros((64, 64, 3), dtype=np.uint8)
    for idx in range(n_samples):
        stem = f"sample_{idx:02d}"
        cv2.imwrite(str(root / "images" / f"{stem}.jpg"), img)
        (root / "labels" / f"{stem}.txt").write_text(
            "0 0.5 0.5 0.4 0.4\n", encoding="utf-8"
        )


def test_prepare_yolo_dataset_default_and_raw(tmp_path: Path) -> None:
    default_ds = resolve_default_dataset_dir()
    assert default_ds.is_dir()
    resolved_yaml = prepare_yolo_dataset(default_ds, tmp_path / "ws_default")
    cfg = yaml.safe_load(resolved_yaml.read_text(encoding="utf-8"))
    assert Path(cfg["path"]) == default_ds.resolve()
    assert cfg["names"][0] == "caixa"

    raw_ds = tmp_path / "custom_obj"
    _create_dummy_raw_dataset(raw_ds, n_samples=5)
    gen_yaml = prepare_yolo_dataset(raw_ds, tmp_path / "ws_custom")
    gen_cfg = yaml.safe_load(gen_yaml.read_text(encoding="utf-8"))
    assert gen_cfg["names"][0] == "meu_objeto"
    assert len(list((tmp_path / "ws_custom" / "prepared_dataset" / "images" / "train").glob("*.jpg"))) == 4
    assert len(list((tmp_path / "ws_custom" / "prepared_dataset" / "images" / "val").glob("*.jpg"))) == 1


def test_run_yolo_training_mocked(tmp_path: Path) -> None:
    raw_ds = tmp_path / "custom_obj"
    _create_dummy_raw_dataset(raw_ds, n_samples=4)
    default_runs_dir = tmp_path / "resources" / "training_runs"
    fake_active_weights = tmp_path / "resources" / "models" / "yolo_best.pt"

    class _FakeYOLO:
        def __init__(self, _model_name: str) -> None:
            self._callbacks = {}

        def add_callback(self, event: str, fn) -> None:
            self._callbacks[event] = fn

        def train(self, **kwargs) -> None:
            run_dir = Path(kwargs["project"]) / kwargs["name"] / "weights"
            run_dir.mkdir(parents=True, exist_ok=True)
            (run_dir / "best.pt").write_bytes(b"fake_trained_weights")

    with (
        patch("ultralytics.models.yolo.YOLO", _FakeYOLO),
        patch(
            "src.training.yolo_trainer.resolve_default_training_runs_dir",
            return_value=default_runs_dir,
        ),
        patch(
            "src.training.yolo_trainer.resolve_default_yolo_weights",
            return_value=fake_active_weights,
        ),
    ):
        res = run_yolo_training(
            dataset_dir=raw_ds,
            project_name="experimento_auto",
            epochs=3,
            activate_in_metrics=True,
        )

    assert res["success"] is True
    assert Path(res["output_dir"]) == default_runs_dir / "experimento_auto"
    assert Path(res["best_weights"]).is_file()
    assert fake_active_weights.is_file()
    assert fake_active_weights.read_bytes() == b"fake_trained_weights"
