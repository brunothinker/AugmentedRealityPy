from pathlib import Path
from unittest.mock import patch

import pytest

from src.reconstruction import run_mono_reconstruction, run_stereo_reconstruction
from src.reconstruction.stereo_reconstruction import resolve_stereo_subfolders
from src.reconstruction.utils import ColmapCommandBuilder
from src.reconstruction.utils.pipeline_runner import (
    copy_and_load_colmap_yaml,
    resolve_default_config_path,
)


def test_colmap_command_builder() -> None:
    builder = ColmapCommandBuilder("colmap")
    cmd = builder.build(
        "feature_extractor",
        {
            "database_path": Path("/tmp/db.sqlite"),
            "SiftExtraction.use_gpu": True,
            "SiftExtraction.upright": False,
            "ignored": None,
        },
    )
    assert cmd == [
        "colmap",
        "feature_extractor",
        "--database_path",
        "/tmp/db.sqlite",
        "--SiftExtraction.use_gpu",
        "1",
        "--SiftExtraction.upright",
        "0",
    ]


def test_resolve_and_copy_yaml_config(tmp_path: Path, fast_colmap_yaml: Path) -> None:
    default_yaml = resolve_default_config_path()
    assert default_yaml.is_file()

    cfg, copied = copy_and_load_colmap_yaml(
        tmp_path / "proj", config_path=fast_colmap_yaml
    )
    assert copied.is_file()
    assert "feature_extractor" in cfg
    assert "poisson_mesher" in cfg


def test_resolve_stereo_subfolders(
    tmp_path: Path, caixa_stereo_dirs: tuple[Path, Path]
) -> None:
    left_src, right_src = caixa_stereo_dirs
    caixa_root = left_src.parent
    left_res, right_res = resolve_stereo_subfolders(caixa_root)
    assert left_res == left_src
    assert right_res == right_src

    # Subpastas com nomes genéricos
    generic_root = tmp_path / "par_generico"
    (generic_root / "cam_a").mkdir(parents=True)
    (generic_root / "cam_b").mkdir(parents=True)
    (generic_root / "cam_a" / "01.jpg").write_bytes(b"img")
    (generic_root / "cam_b" / "01.jpg").write_bytes(b"img")
    a_dir, b_dir = resolve_stereo_subfolders(generic_root)
    assert a_dir.name == "cam_a"
    assert b_dir.name == "cam_b"

    # Deve falhar se houver != 2 subpastas
    bad_root = tmp_path / "invalido"
    (bad_root / "unica").mkdir(parents=True)
    with pytest.raises(ValueError):
        resolve_stereo_subfolders(bad_root)


def test_mono_reconstruction_orchestration_mocked(
    tmp_path: Path, caixa_stereo_dirs: tuple[Path, Path], fast_colmap_yaml: Path
) -> None:
    left_dir, _ = caixa_stereo_dirs
    out_dir = tmp_path / "mono_mock"

    def _fake_colmap(command: list[str], **_kwargs) -> None:
        if command[1] == "mapper":
            (out_dir / "sparse" / "0").mkdir(parents=True, exist_ok=True)

    with patch(
        "src.reconstruction.utils.pipeline_runner.run_colmap_command",
        side_effect=_fake_colmap,
    ) as mock_run:
        res = run_mono_reconstruction(
            frames_dir=left_dir,
            output_project_dir=out_dir,
            config_path=fast_colmap_yaml,
        )

    assert res["success"] is True
    assert mock_run.call_count == 7
    assert (out_dir / "configs" / fast_colmap_yaml.name).is_file()


def test_stereo_reconstruction_orchestration_mocked(
    tmp_path: Path, caixa_stereo_dirs: tuple[Path, Path], fast_colmap_yaml: Path
) -> None:
    left_dir, _ = caixa_stereo_dirs
    caixa_root = left_dir.parent
    out_dir = tmp_path / "stereo_mock"

    def _fake_colmap(command: list[str], **_kwargs) -> None:
        if command[1] == "mapper":
            (out_dir / "sparse" / "0").mkdir(parents=True, exist_ok=True)
        elif command[1] == "bundle_adjuster":
            rig_dir = out_dir / "sparse" / "rig"
            rig_dir.mkdir(parents=True, exist_ok=True)
            (rig_dir / "cameras.bin").write_bytes(b"")

    with patch(
        "src.reconstruction.utils.pipeline_runner.run_colmap_command",
        side_effect=_fake_colmap,
    ) as mock_run:
        res = run_stereo_reconstruction(
            stereo_root_dir=caixa_root,
            output_project_dir=out_dir,
            baseline_meters=0.065,
            config_path=fast_colmap_yaml,
        )

    assert res["success"] is True
    assert mock_run.call_count == 9
    assert (out_dir / "rig_config.json").is_file()
    assert (out_dir / "fluxo_reconstrucao.log").is_file()
    assert len(list((out_dir / "images" / "esquerda").glob("*.jpg"))) == 9
    assert len(list((out_dir / "images" / "direita").glob("*.jpg"))) == 9
