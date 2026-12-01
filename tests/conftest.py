from pathlib import Path
from typing import Any

import cv2
import numpy as np
import pytest


@pytest.fixture(scope="session")
def project_root() -> Path:
    return Path(__file__).resolve().parent.parent


@pytest.fixture(scope="session")
def assets_dir(project_root: Path) -> Path:
    return project_root / "assets"


@pytest.fixture(scope="session")
def fast_colmap_yaml(assets_dir: Path) -> Path:
    yaml_path = assets_dir / "colmap_config.yaml"
    assert yaml_path.is_file(), f"YAML rápido de teste não encontrado: {yaml_path}"
    return yaml_path


@pytest.fixture(scope="session")
def caixa_stereo_dirs(assets_dir: Path) -> tuple[Path, Path]:
    left_dir = assets_dir / "caixa" / "esquerda"
    right_dir = assets_dir / "caixa" / "direita"
    assert left_dir.is_dir() and right_dir.is_dir()
    return left_dir, right_dir


@pytest.fixture
def synthetic_video(tmp_path: Path) -> Path:
    """Gera um vídeo sintético curto (30 frames, 10 FPS = 3s) em disco."""
    video_path = tmp_path / "sample_video.mp4"
    width, height, fps, total_frames = 320, 240, 10.0, 30
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(video_path), fourcc, fps, (width, height))
    assert writer.isOpened(), "OpenCV VideoWriter falhou ao criar vídeo de teste."

    for idx in range(total_frames):
        frame = np.zeros((height, width, 3), dtype=np.uint8)
        frame[:, :] = ((idx * 8) % 255, (idx * 5) % 255, 120)
        cv2.putText(
            frame,
            f"F{idx:02d}",
            (40, 130),
            cv2.FONT_HERSHEY_SIMPLEX,
            1.2,
            (255, 255, 255),
            2,
        )
        writer.write(frame)
    writer.release()
    return video_path


class FakePage:
    """Stub leve de ft.Page para testar controllers e páginas sem abrir janela."""

    def __init__(self) -> None:
        self.services: list[Any] = []
        self.dialogs: list[Any] = []
        self.title: str = ""
        self.theme_mode: Any = None
        self.on_keyboard_event: Any = None
        self.updated_count: int = 0

    def update(self) -> None:
        self.updated_count += 1

    def show_dialog(self, dialog: Any) -> None:
        self.dialogs.append(dialog)

    def pop_dialog(self) -> None:
        if self.dialogs:
            self.dialogs.pop()


@pytest.fixture
def fake_page() -> FakePage:
    return FakePage()
