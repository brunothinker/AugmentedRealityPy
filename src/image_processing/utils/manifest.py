"""Geração do manifesto JSON para reprodutibilidade dos experimentos."""

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


def save_processing_manifest(
    output_dir: Path,
    input_dir: Path,
    steps: list[dict[str, Any]],
    total_images: int,
    elapsed_seconds: float,
) -> Path:
    """Salva o registro exato das etapas e parâmetros aplicados na pasta de saída."""
    output_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = output_dir / "processing_manifest.json"

    payload = {
        "timestamp_utc": datetime.now(UTC).isoformat(),
        "input_dir": str(input_dir.resolve()),
        "output_dir": str(output_dir.resolve()),
        "total_images": total_images,
        "elapsed_seconds": round(elapsed_seconds, 3),
        "pipeline_steps": steps,
    }

    manifest_path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return manifest_path