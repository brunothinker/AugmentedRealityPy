import struct
from pathlib import Path

import pyvista as pv

from src.projection import render_synthetic_views
from src.projection.utils import (
    organize_rendered_views,
    read_cameras_binary,
    read_images_binary,
    resolve_reconstruction_mesh,
    resolve_sparse_model_dir,
)


def _write_fake_colmap_reconstruction(project_dir: Path) -> None:
    sparse_dir = project_dir / "sparse" / "0"
    dense_dir = project_dir / "dense"
    sparse_dir.mkdir(parents=True, exist_ok=True)
    dense_dir.mkdir(parents=True, exist_ok=True)

    # cameras.bin: 1 câmera PINHOLE (model_id=1, 4 params: fx, fy, cx, cy)
    with open(sparse_dir / "cameras.bin", "wb") as f:
        f.write(struct.pack("<Q", 1))
        f.write(struct.pack("<iiQQ", 1, 1, 160, 120))
        f.write(struct.pack("<4d", 150.0, 150.0, 80.0, 60.0))

    # images.bin: 2 poses (esquerda/ e direita/) olhando para a origem a partir de z=-3
    poses = [
        (1, (1.0, 0.0, 0.0, 0.0), (0.0, 0.0, 3.0), 1, b"esquerda/img_01.jpg\x00"),
        (2, (1.0, 0.0, 0.0, 0.0), (-0.1, 0.0, 3.0), 1, b"direita/img_01.jpg\x00"),
    ]
    with open(sparse_dir / "images.bin", "wb") as f:
        f.write(struct.pack("<Q", len(poses)))
        for img_id, qvec, tvec, cam_id, name_bytes in poses:
            f.write(struct.pack("<idddddddi", img_id, *qvec, *tvec, cam_id))
            f.write(name_bytes)
            f.write(struct.pack("<Q", 0))  # 0 pontos 2D

    # Malha 3D simples na origem
    cube = pv.Cube(center=(0.0, 0.0, 0.0), x_length=1.0, y_length=1.0, z_length=1.0)
    cube.save(str(dense_dir / "malha_final.ply"))


def test_organize_rendered_views(tmp_path: Path) -> None:
    p_left = organize_rendered_views(tmp_path, "esquerda/2026-06-19_uw.jpg")
    p_mono = organize_rendered_views(tmp_path, "frame_0001.jpg")
    assert p_left == tmp_path / "esquerda" / "2026-06-19_uw.png"
    assert p_mono == tmp_path / "frame_0001.png"


def test_binary_readers_and_synthetic_render(tmp_path: Path) -> None:
    rec_dir = tmp_path / "rec_sintetica"
    out_dir = tmp_path / "renders"
    _write_fake_colmap_reconstruction(rec_dir)

    sparse = resolve_sparse_model_dir(rec_dir)
    mesh = resolve_reconstruction_mesh(rec_dir)
    cams = read_cameras_binary(sparse / "cameras.bin")
    imgs = read_images_binary(sparse / "images.bin")

    assert mesh.name == "malha_final.ply"
    assert cams[1].model_name == "PINHOLE"
    assert cams[1].focal_length_y == 150.0
    assert len(imgs) == 2

    res = render_synthetic_views(reconstruction_dir=rec_dir, output_dir=out_dir)
    assert res["success"] is True
    assert res["rendered_views"] == 2
    assert (out_dir / "esquerda" / "img_01.png").is_file()
    assert (out_dir / "direita" / "img_01.png").is_file()
