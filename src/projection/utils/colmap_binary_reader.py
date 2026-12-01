import struct
from dataclasses import dataclass
from pathlib import Path

import numpy as np

# Mapeamento oficial COLMAP: model_id -> (nome, num_params, indice_fy)
_CAMERA_MODELS: dict[int, tuple[str, int, int]] = {
    0: ("SIMPLE_PINHOLE", 3, 0),
    1: ("PINHOLE", 4, 1),
    2: ("SIMPLE_RADIAL", 4, 0),
    3: ("RADIAL", 5, 0),
    4: ("OPENCV", 8, 1),
    5: ("OPENCV_FISHEYE", 8, 1),
    6: ("FULL_OPENCV", 12, 1),
    7: ("FOV", 5, 1),
    8: ("SIMPLE_RADIAL_FISHEYE", 4, 0),
    9: ("RADIAL_FISHEYE", 5, 0),
    10: ("THIN_PRISM_FISHEYE", 12, 1),
}


@dataclass(frozen=True)
class ColmapCamera:
    """Representa os parâmetros intrínsecos de uma câmera lida de cameras.bin.

    Attributes:
        camera_id: Identificador único da câmera no banco COLMAP.
        model_id: Código numérico do modelo de câmera COLMAP.
        width: Largura da imagem em pixels.
        height: Altura da imagem em pixels.
        params: Vetor NumPy com os parâmetros intrínsecos e coeficientes de distorção.
    """

    camera_id: int
    model_id: int
    width: int
    height: int
    params: np.ndarray

    @property
    def model_name(self) -> str:
        """Retorna o nome textual do modelo de câmera COLMAP.

        Returns:
            Nome do modelo (ex.: 'SIMPLE_RADIAL', 'PINHOLE').
        """
        info = _CAMERA_MODELS.get(self.model_id)
        return info[0] if info is not None else f"UNKNOWN_{self.model_id}"

    @property
    def focal_length_y(self) -> float:
        """Retorna a distância focal vertical (fy ou f) conforme o modelo da câmera.

        Returns:
            Valor da distância focal em pixels.
        """
        if len(self.params) == 0:
            return float(self.height)
        info = _CAMERA_MODELS.get(self.model_id)
        fy_idx = info[2] if info is not None else (1 if len(self.params) > 1 else 0)
        fy_idx = min(fy_idx, len(self.params) - 1)
        return float(self.params[fy_idx])


@dataclass(frozen=True)
class ColmapImagePose:
    """Representa a pose extrínseca de uma imagem calibrada lida de images.bin.

    Attributes:
        image_id: Identificador único da imagem no COLMAP.
        qvec: Quatérnio de rotação (qw, qx, qy, qz) do mundo para a câmera.
        tvec: Vetor de translação (tx, ty, tz) do mundo para a câmera.
        camera_id: Identificador da câmera associada a esta imagem.
        name: Caminho relativo do arquivo de imagem original.
    """

    image_id: int
    qvec: np.ndarray
    tvec: np.ndarray
    camera_id: int
    name: str

    def world_to_camera_matrix(self) -> np.ndarray:
        """Constrói a matriz homogênea 4x4 de transformação mundo-para-câmera.

        Returns:
            Matriz NumPy 4x4 (float64) representando a pose extrínseca.
        """
        qw, qx, qy, qz = self.qvec
        rot = np.array(
            [
                [
                    1 - 2 * qy**2 - 2 * qz**2,
                    2 * qx * qy - 2 * qz * qw,
                    2 * qx * qz + 2 * qy * qw,
                ],
                [
                    2 * qx * qy + 2 * qz * qw,
                    1 - 2 * qx**2 - 2 * qz**2,
                    2 * qy * qz - 2 * qx * qw,
                ],
                [
                    2 * qx * qz - 2 * qy * qw,
                    2 * qy * qz + 2 * qx * qw,
                    1 - 2 * qx**2 - 2 * qy**2,
                ],
            ],
            dtype=np.float64,
        )
        mat = np.eye(4, dtype=np.float64)
        mat[:3, :3] = rot
        mat[:3, 3] = self.tvec
        return mat


def resolve_sparse_model_dir(project_or_sparse_dir: Path) -> Path:
    """Localiza o diretório contendo cameras.bin e images.bin dentro da reconstrução.

    Args:
        project_or_sparse_dir: Pasta raiz do projeto de reconstrução ou pasta esparsa direta.

    Returns:
        Caminho do diretório que contém os arquivos binários de câmera e poses.

    Raises:
        FileNotFoundError: Se cameras.bin e images.bin não forem encontrados.
    """
    candidates = [
        project_or_sparse_dir,
        project_or_sparse_dir / "dense" / "sparse",
        project_or_sparse_dir / "sparse" / "rig",
        project_or_sparse_dir / "sparse" / "0_rigged",
        project_or_sparse_dir / "sparse_rig",
        project_or_sparse_dir / "sparse" / "0",
        project_or_sparse_dir / "sparse",
        project_or_sparse_dir / "0",
    ]
    for candidate in candidates:
        if (candidate / "cameras.bin").is_file() and (
            candidate / "images.bin"
        ).is_file():
            return candidate
    raise FileNotFoundError(
        f"Arquivos 'cameras.bin' e 'images.bin' não encontrados a partir de '{project_or_sparse_dir}'."
    )


def resolve_reconstruction_mesh(project_dir: Path) -> Path:
    """Localiza a malha 3D gerada dentro da pasta raiz de uma reconstrução.

    Args:
        project_dir: Diretório raiz do projeto de reconstrução (ou caminho direto da malha).

    Returns:
        Caminho do arquivo de malha 3D encontrado.

    Raises:
        FileNotFoundError: Se nenhum arquivo de malha conhecido for encontrado.
    """
    if project_dir.is_file():
        return project_dir

    candidates = [
        project_dir / "dense" / "malha_final.ply",
        project_dir / "dense" / "meshed_poisson.ply",
        project_dir / "dense" / "modelo_fusionado.ply",
        project_dir / "dense" / "fused.ply",
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate

    raise FileNotFoundError(
        f"Nenhuma malha 3D ('dense/malha_final.ply' ou 'dense/modelo_fusionado.ply') encontrada em '{project_dir}'."
    )


def read_cameras_binary(cameras_bin_path: Path) -> dict[int, ColmapCamera]:
    """Lê o arquivo binário cameras.bin do COLMAP.

    Args:
        cameras_bin_path: Caminho para o arquivo cameras.bin.

    Returns:
        Dicionário mapeando camera_id para instâncias de ColmapCamera.

    Raises:
        ValueError: Se o arquivo contiver um model_id de câmera desconhecido.
    """
    cameras: dict[int, ColmapCamera] = {}
    with open(cameras_bin_path, "rb") as f:
        num_cameras = struct.unpack("<Q", f.read(8))[0]
        for _ in range(num_cameras):
            cam_id, model_id, width, height = struct.unpack("<iiQQ", f.read(24))
            info = _CAMERA_MODELS.get(model_id)
            if info is None:
                raise ValueError(
                    f"Modelo de câmera COLMAP não suportado (model_id={model_id}) em '{cameras_bin_path}'."
                )
            num_params = info[1]
            params = np.array(
                struct.unpack(f"<{num_params}d", f.read(8 * num_params)),
                dtype=np.float64,
            )
            cameras[cam_id] = ColmapCamera(cam_id, model_id, width, height, params)
    return cameras


def read_images_binary(images_bin_path: Path) -> dict[int, ColmapImagePose]:
    """Lê as poses de câmera do arquivo binário images.bin do COLMAP.

    Args:
        images_bin_path: Caminho para o arquivo images.bin.

    Returns:
        Dicionário mapeando image_id para instâncias de ColmapImagePose.
    """
    images: dict[int, ColmapImagePose] = {}
    with open(images_bin_path, "rb") as f:
        num_images = struct.unpack("<Q", f.read(8))[0]
        for _ in range(num_images):
            header = struct.unpack("<idddddddi", f.read(64))
            image_id = header[0]
            qvec = np.array(header[1:5], dtype=np.float64)
            tvec = np.array(header[5:8], dtype=np.float64)
            camera_id = header[8]

            name_chars: list[bytes] = []
            while True:
                ch = f.read(1)
                if ch == b"\x00" or not ch:
                    break
                name_chars.append(ch)
            name = b"".join(name_chars).decode("utf-8", errors="replace")

            # Ignora o bloco de pontos 2D observados para avançar até a próxima imagem
            num_points2d = struct.unpack("<Q", f.read(8))[0]
            f.seek(num_points2d * 24, 1)

            images[image_id] = ColmapImagePose(image_id, qvec, tvec, camera_id, name)
    return images
