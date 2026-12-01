import shutil
from pathlib import Path

import pytest

from src.projection import render_synthetic_views
from src.reconstruction import run_stereo_reconstruction


@pytest.mark.slow
def test_stereo_reconstruction_and_projection_e2e(
    tmp_path: Path,
    caixa_stereo_dirs: tuple[Path, Path],
    fast_colmap_yaml: Path,
) -> None:
    """Roda reconstrução estéreo real com resources/sample_data/caixa e encadeia na projeção sintética."""
    if shutil.which("colmap") is None:
        pytest.skip("Executável 'colmap' não encontrado no PATH.")

    left_dir, right_dir = caixa_stereo_dirs
    rec_out = tmp_path / "caixa_stereo_rec"
    proj_out = tmp_path / "caixa_projecoes"

    rec_result = run_stereo_reconstruction(
        left_dir=left_dir,
        right_dir=right_dir,
        output_project_dir=rec_out,
        baseline_meters=0.08,
        config_path=fast_colmap_yaml,
    )
    assert rec_result["success"] is True
    assert (rec_out / "dense" / "malha_final.ply").is_file()

    proj_result = render_synthetic_views(
        reconstruction_dir=rec_out,
        output_dir=proj_out,
    )
    assert proj_result["success"] is True
    assert proj_result["rendered_views"] > 0

    rendered_left = list((proj_out / "esquerda").glob("*.png"))
    rendered_right = list((proj_out / "direita").glob("*.png"))
    assert len(rendered_left) + len(rendered_right) == proj_result["rendered_views"]
