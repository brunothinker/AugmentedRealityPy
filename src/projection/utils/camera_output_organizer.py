from pathlib import Path


def organize_rendered_views(
    output_dir: Path,
    pose_name: str,
    camera_prefixes: tuple[str, ...] = ("esquerda", "direita"),
) -> Path:
    """Resolve o caminho de saída de uma vista renderizada, separando por subpasta de câmera.

    Args:
        output_dir: Diretório raiz onde as renderizações serão salvas.
        pose_name: Nome relativo da imagem registrado no images.bin do COLMAP.
        camera_prefixes: Prefixos de subpastas reconhecidos para organização estéreo.

    Returns:
        Caminho completo do arquivo PNG de destino.
    """
    normalized = pose_name.replace("\\", "/")
    parts = [p for p in normalized.split("/") if p]

    if len(parts) > 1 and parts[0].lower() in {c.lower() for c in camera_prefixes}:
        target_dir = output_dir / parts[0]
        target_dir.mkdir(parents=True, exist_ok=True)
        return target_dir / Path(parts[-1]).with_suffix(".png").name

    output_dir.mkdir(parents=True, exist_ok=True)
    return output_dir / Path(parts[-1]).with_suffix(".png").name
