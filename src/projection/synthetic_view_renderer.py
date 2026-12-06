import logging
import os
import tempfile
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

if os.name == "posix":
    os.environ.setdefault("VTK_DEFAULT_OPENGL_WINDOW", "vtkEGLRenderWindow")

import numpy as np
import pyvista as pv

from src.formats import SUPPORTED_MESH_EXTENSIONS
from src.projection.utils.camera_output_organizer import organize_rendered_views
from src.projection.utils.colmap_binary_reader import (
    read_cameras_binary,
    read_images_binary,
    resolve_reconstruction_mesh,
    resolve_sparse_model_dir,
)
from src.utils.cleanup import safe_cleanup_session
from src.utils.execution_timer import track_execution
from src.utils.progress import ProgressInfo

logger = logging.getLogger(__name__)


def _atomic_save_screenshot(plotter: pv.Plotter, target_path: Path) -> None:
    """Captura e grava uma imagem de renderização do PyVista de forma atômica.

    Args:
        plotter: Instância ativa do PyVista Plotter off-screen.
        target_path: Caminho final do arquivo PNG a ser salvo.
    """
    target_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        dir=target_path.parent,
        prefix=f".{target_path.stem}_tmp_",
        suffix=".png",
        delete=False,
    ) as tmp:
        tmp_path = Path(tmp.name)

    try:
        plotter.screenshot(str(tmp_path))
        os.replace(tmp_path, target_path)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise


def _configure_mesh_appearance(
    plotter: pv.Plotter, mesh: pv.DataSet | pv.MultiBlock
) -> None:
    """Adiciona a malha 3D ao Plotter preservando cores por vértice ou textura."""
    if isinstance(mesh, pv.DataSet) and (
        mesh.active_scalars_name is not None
        or "RGB" in mesh.point_data
        or "Colors" in mesh.point_data
    ):
        plotter.add_mesh(mesh, rgb=True, smooth_shading=True)
    elif hasattr(mesh, "textures") and len(mesh.textures) > 0:
        plotter.add_mesh(
            mesh,
            texture=next(iter(mesh.textures.values())),
            smooth_shading=True,
        )
    else:
        plotter.add_mesh(mesh, smooth_shading=True)


def render_synthetic_views(
    reconstruction_dir: Path,
    output_dir: Path,
    mesh_path: Path | None = None,
    background_color: str = "black",
    progress_callback: Callable[[ProgressInfo], None] | None = None,
    cancel_event: threading.Event | None = None,
) -> dict[str, Any]:
    """Renderiza vistas sintéticas off-screen da malha 3D alinhadas às poses calibradas.

    Args:
        reconstruction_dir: Pasta raiz da reconstrução contendo sparse/ e dense/.
        output_dir: Diretório onde as imagens PNG renderizadas serão armazenadas.
        mesh_path: Caminho opcional da malha 3D; se omitido, busca automaticamente na reconstrução.
        background_color: Cor de fundo aplicada à cena renderizada.
        progress_callback: Função opcional para reportar o progresso vista a vista.
        cancel_event: Evento de threading sinalizando interrupção pelo usuário.

    Returns:
        Dicionário com status, caminhos utilizados, contagem de vistas e tempo total.

    Raises:
        FileNotFoundError: Se o diretório de reconstrução ou a malha 3D não existirem.
        ValueError: Se nenhuma pose de câmera for encontrada em images.bin.
        InterruptedError: Se a renderização for cancelada via cancel_event.
    """
    if not reconstruction_dir.is_dir():
        raise FileNotFoundError(
            f"Diretório de reconstrução não encontrado: '{reconstruction_dir}'"
        )

    resolved_mesh = (
        mesh_path
        if mesh_path is not None
        else resolve_reconstruction_mesh(reconstruction_dir)
    )
    if (
        not resolved_mesh.is_file()
        or resolved_mesh.suffix.lower() not in SUPPORTED_MESH_EXTENSIONS
    ):
        raise FileNotFoundError(
            f"Malha 3D inválida ou não encontrada: '{resolved_mesh}'"
        )

    sparse_dir = resolve_sparse_model_dir(reconstruction_dir)
    cameras = read_cameras_binary(sparse_dir / "cameras.bin")
    poses = sorted(
        read_images_binary(sparse_dir / "images.bin").values(), key=lambda p: p.name
    )

    if not poses:
        raise ValueError("Nenhuma pose de câmera encontrada em 'images.bin'.")

    total = len(poses)
    rendered_count = 0

    with track_execution(
        logger,
        f"Projeção Sintética ({reconstruction_dir.name} -> {resolved_mesh.name}, {total} vistas)",
    ) as stats:
        mesh = pv.read(str(resolved_mesh))
        first_cam = cameras[poses[0].camera_id]

        plotter = pv.Plotter(
            off_screen=True,
            window_size=[int(first_cam.width), int(first_cam.height)],
        )
        plotter.background_color = pv.Color(background_color)
        plotter.enable_eye_dome_lighting()  # type: ignore[call-arg]
        _configure_mesh_appearance(plotter, mesh)

        start_time = time.perf_counter()
        try:
            for idx, pose in enumerate(poses, start=1):
                if cancel_event and cancel_event.is_set():
                    raise InterruptedError("CANCELLED_BY_USER")

                cam = cameras[pose.camera_id]
                cam_size = [int(cam.width), int(cam.height)]
                if list(plotter.window_size) != cam_size:
                    plotter.window_size = cam_size

                # Converte pose world-to-camera do COLMAP para vetores de câmera do VTK/PyVista
                w2c = pose.world_to_camera_matrix()
                c2w = np.linalg.inv(w2c)
                cam_pos = c2w[:3, 3]
                view_dir = c2w[:3, 2]
                up_vec = -c2w[:3, 1]

                fy = cam.focal_length_y
                fov_y = float(np.degrees(2.0 * np.arctan(cam.height / (2.0 * fy))))

                plotter.camera_position = [
                    tuple(cam_pos),
                    tuple(cam_pos + view_dir),
                    tuple(up_vec),
                ]
                plotter.camera.view_angle = fov_y
                plotter.render()

                out_file = organize_rendered_views(output_dir, pose.name)
                _atomic_save_screenshot(plotter, out_file)
                rendered_count += 1
                logger.info(
                    "[OK] Vista %d/%d renderizada: %s (faltam %d)",
                    idx,
                    total,
                    out_file.name,
                    total - idx,
                )

                elapsed = time.perf_counter() - start_time
                eta = (elapsed / idx) * (total - idx) if idx < total else 0.0
                if progress_callback:
                    progress_callback(
                        ProgressInfo(
                            current=idx,
                            total=total,
                            current_item=out_file.name,
                            elapsed_seconds=round(elapsed, 2),
                            eta_seconds=round(eta, 2),
                        )
                    )
        except InterruptedError:
            safe_cleanup_session(output_dir)
            raise
        finally:
            plotter.close()

    return {
        "success": rendered_count > 0,
        "output_dir": str(output_dir),
        "mesh_used": str(resolved_mesh),
        "sparse_used": str(sparse_dir),
        "rendered_views": rendered_count,
        "elapsed_seconds": stats.elapsed_seconds,
    }
