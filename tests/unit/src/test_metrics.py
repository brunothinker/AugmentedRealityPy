from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np

from src.metrics import run_metrics
from src.metrics.strategies import EvaluationContext, discover_metrics


def _make_box_image(size: tuple[int, int] = (120, 160), shift_x: int = 0) -> np.ndarray:
    h, w = size
    img = np.zeros((h, w, 3), dtype=np.uint8)
    cv2.rectangle(img, (30 + shift_x, 25), (120 + shift_x, 95), (180, 140, 100), -1)
    cv2.line(img, (55 + shift_x, 25), (55 + shift_x, 95), (90, 70, 50), 2)
    return img


def _make_box_mask(size: tuple[int, int] = (120, 160), shift_x: int = 0) -> np.ndarray:
    h, w = size
    mask = np.zeros((h, w), dtype=np.uint8)
    cv2.rectangle(mask, (30 + shift_x, 25), (120 + shift_x, 95), 255, -1)
    return mask


def test_discover_and_compute_all_five_strategies() -> None:
    registry = discover_metrics()
    assert set(registry.keys()) == {
        "silhouette",
        "topology",
        "depth_normals",
        "internal_edges",
        "texture",
    }

    ctx = EvaluationContext(
        view_name="vista_01_1x",
        camera_type="1x",
        real_bgr=_make_box_image(shift_x=0),
        render_bgr=_make_box_image(shift_x=2),
        mask_gt=_make_box_mask(shift_x=0),
        mask_pred=_make_box_mask(shift_x=2),
        bbox_gt=[30.0, 25.0, 120.0, 95.0],
        bbox_pred=[32.0, 25.0, 122.0, 95.0],
        yolo_conf=0.92,
    )

    for metric_cls in registry.values():
        scores = metric_cls().compute(ctx)
        assert len(scores) >= 1
        for val in scores.values():
            assert isinstance(val, float)


def test_run_metrics_generates_json_and_csv_reports(tmp_path: Path) -> None:
    real_dir = tmp_path / "fotos_reais"
    proj_dir = tmp_path / "projecao_3d"
    gt_dir = tmp_path / "gt_cache"
    out_dir = tmp_path / "avaliacao_out"

    (real_dir / "direita").mkdir(parents=True)
    (real_dir / "esquerda").mkdir(parents=True)
    (proj_dir / "direita").mkdir(parents=True)
    (proj_dir / "esquerda").mkdir(parents=True)
    (gt_dir / "direita").mkdir(parents=True)
    (gt_dir / "esquerda").mkdir(parents=True)

    cv2.imwrite(str(real_dir / "direita" / "v1_1x.jpg"), _make_box_image(shift_x=0))
    cv2.imwrite(str(real_dir / "esquerda" / "v1_uw.jpg"), _make_box_image(shift_x=0))
    cv2.imwrite(str(proj_dir / "direita" / "v1_1x.png"), _make_box_image(shift_x=1))
    cv2.imwrite(str(proj_dir / "esquerda" / "v1_uw.png"), _make_box_image(shift_x=3))
    cv2.imwrite(str(gt_dir / "direita" / "v1_1x.png"), _make_box_mask(shift_x=0))
    cv2.imwrite(str(gt_dir / "esquerda" / "v1_uw.png"), _make_box_mask(shift_x=0))

    fake_weights = tmp_path / "yolo_best.pt"
    fake_weights.write_bytes(b"fake")

    class _FakeExtractor:
        def __init__(self, **_kwargs) -> None:
            pass

        def ensure_ground_truth_masks(self, gt_masks_dir: Path, **_kwargs) -> list[Path]:
            return sorted(gt_masks_dir.rglob("*.png"))

        def find_hole_centroids(self, *_args, **_kwargs) -> list[list[float]]:
            return []

        def extract_mask(self, *_args, **_kwargs):
            return _make_box_mask(shift_x=1), [31.0, 25.0, 121.0, 95.0], 0.95

    with patch("src.metrics.evaluator.MaskExtractor", _FakeExtractor):
        res = run_metrics(
            projection_dir=proj_dir,
            real_dir=real_dir,
            output_project_dir=out_dir,
            yolo_weights_path=fake_weights,
            gt_masks_dir=gt_dir,
        )

    assert res["success"] is True
    assert res["evaluated_views"] == 2
    summary_json = Path(res["summary_json"])
    summary_csv = Path(res["summary_csv"])
    details_csv = Path(res["details_csv"])
    assert summary_json.is_file()
    assert summary_csv.is_file()
    assert details_csv.is_file()
    assert not (out_dir / "avaliacao_metricas.log").exists()

    content = summary_json.read_text(encoding="utf-8")
    assert "silhouette.iou_pct" in content
    assert "maior_melhor" in content
