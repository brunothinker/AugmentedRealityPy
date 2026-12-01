"""Extensões de arquivos suportadas pelos módulos de aquisição, reconstrução e projeção."""

SUPPORTED_IMAGE_EXTENSIONS: frozenset[str] = frozenset(
    {".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".tif"}
)

SUPPORTED_VIDEO_EXTENSIONS: frozenset[str] = frozenset(
    {".mp4", ".mkv", ".avi", ".mov", ".webm"}
)

SUPPORTED_MESH_EXTENSIONS: frozenset[str] = frozenset({".ply", ".obj", ".stl"})
