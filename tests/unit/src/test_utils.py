import logging
from pathlib import Path

import pytest

from src.utils.cleanup import remove_intermediate_stereo_files, safe_cleanup_session
from src.utils.execution_timer import format_duration, track_execution
from src.utils.progress import ProgressInfo


def test_format_duration() -> None:
    assert format_duration(12.345) == "12.35s"
    assert format_duration(125.5) == "2m 5.50s"
    assert format_duration(3665.0) == "1h 1m 5.0s"


def test_track_execution_success_and_error() -> None:
    logger = logging.getLogger("src.test_timer")
    with track_execution(logger, "operacao_ok") as stats:
        pass
    assert stats.success is True
    assert stats.elapsed_seconds >= 0.0

    with (
        pytest.raises(ValueError),
        track_execution(logger, "operacao_erro") as err_stats,
    ):
        raise ValueError("falha simulada")
    assert err_stats.success is False


def test_progress_info_properties() -> None:
    info = ProgressInfo(
        current=3,
        total=12,
        current_item="img_03.jpg",
        elapsed_seconds=1.5,
        eta_seconds=4.5,
    )
    assert info.fraction == pytest.approx(0.25)
    assert info.percentage == 25.0

    empty = ProgressInfo(
        current=0, total=0, current_item="", elapsed_seconds=0.0, eta_seconds=None
    )
    assert empty.fraction == 0.0
    assert empty.percentage == 0.0


def test_safe_cleanup_protects_input_dir(tmp_path: Path) -> None:
    in_dir = tmp_path / "entrada"
    in_dir.mkdir()
    marker = in_dir / "foto.jpg"
    marker.write_bytes(b"123")

    safe_cleanup_session(in_dir, input_dir=in_dir)
    assert marker.is_file(), "safe_cleanup_session não deve apagar a pasta de entrada."

    out_dir = tmp_path / "saida_parcial"
    out_dir.mkdir()
    (out_dir / "temp.txt").write_text("x", encoding="utf-8")
    safe_cleanup_session(out_dir, input_dir=in_dir)
    assert not out_dir.exists()


def test_remove_intermediate_stereo_files(tmp_path: Path) -> None:
    stereo_dir = tmp_path / "dense" / "stereo"
    for sub in ("depth_maps", "normal_maps", "consistency_graphs"):
        d = stereo_dir / sub
        d.mkdir(parents=True)
        (d / "data.bin").write_bytes(b"0")

    remove_intermediate_stereo_files(tmp_path)
    assert not stereo_dir.exists()
