import threading
from pathlib import Path

import pytest

from src.acquisition import extract_frames_from_video
from src.acquisition.utils import probe_video


def test_probe_video_valid_and_invalid(synthetic_video: Path, tmp_path: Path) -> None:
    meta = probe_video(synthetic_video)
    assert meta.width == 320
    assert meta.height == 240
    assert meta.fps == pytest.approx(10.0)
    assert meta.total_frames == 30
    assert meta.duration_seconds == pytest.approx(3.0)

    with pytest.raises(FileNotFoundError):
        probe_video(tmp_path / "inexistente.mp4")

    bad_ext = tmp_path / "arquivo.txt"
    bad_ext.write_text("nao eh video", encoding="utf-8")
    with pytest.raises(ValueError):
        probe_video(bad_ext)


def test_extract_frames_from_video_fps_and_cancel(
    synthetic_video: Path, tmp_path: Path
) -> None:
    out_dir = tmp_path / "frames_out"
    progress_events = []

    result = extract_frames_from_video(
        video_path=synthetic_video,
        output_dir=out_dir,
        fps_target=5.0,  # 10 FPS original -> step=2 -> 15 frames
        progress_callback=progress_events.append,
    )
    assert result["success"] is True
    assert result["step"] == 2
    assert result["saved_frames"] == 15
    assert len(list(out_dir.glob("frame_*.jpg"))) == 15
    assert len(progress_events) > 0

    # Testa cancelamento imediato
    cancel_dir = tmp_path / "frames_cancel"
    cancel_ev = threading.Event()
    cancel_ev.set()
    with pytest.raises(InterruptedError):
        extract_frames_from_video(
            video_path=synthetic_video,
            output_dir=cancel_dir,
            cancel_event=cancel_ev,
        )
    assert not cancel_dir.exists()
