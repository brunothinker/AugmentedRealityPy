"""Extrator compartilhado de segmentação combinando YOLOv8 e SAM 2.1.

Responsável por detectar a região de interesse (bounding box) e extrair
máscaras binárias pixel a pixel, com suporte a prompts negativos para
preservar cavidades internas e geração automática de máscaras Ground Truth.
"""

import logging
import os
import threading
from collections.abc import Callable
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from src.formats import SUPPORTED_IMAGE_EXTENSIONS

logger = logging.getLogger(__name__)


@contextmanager
def suppress_c_stderr():
    """Redireciona temporariamente o descritor ``stderr`` (fd 2) para ``/dev/null``."""
    stderr_fd = os.dup(2)
    devnull = os.open(os.devnull, os.O_WRONLY)
    os.dup2(devnull, 2)
    os.close(devnull)
    try:
        yield
    finally:
        os.dup2(stderr_fd, 2)
        os.close(stderr_fd)


def imread_quiet(path: Path, flags: int = cv2.IMREAD_COLOR) -> np.ndarray | None:
    """Lê uma imagem com OpenCV suprimindo avisos de metadados JPEG no terminal.

    Args:
        path: Caminho do arquivo de imagem.
        flags: Flags de leitura do OpenCV (padrão ``cv2.IMREAD_COLOR``).

    Returns:
        Matriz NumPy da imagem lida ou None se falhar.
    """
    with suppress_c_stderr():
        return cv2.imread(str(path), flags)


class MaskExtractor:
    """Combina detecção de objetos via YOLO com segmentação fina via SAM."""

    def __init__(
        self,
        yolo_weights_path: Path,
        sam_weights_path: Path | str = "sam2.1_b.pt",
        conf_threshold: float = 0.15,
    ) -> None:
        """Inicializa os modelos YOLO e SAM em memória.

        Args:
            yolo_weights_path: Caminho para os pesos treinados do YOLO (.pt).
            sam_weights_path: Caminho ou identificador dos pesos do SAM 2.1.
            conf_threshold: Limiar mínimo de confiança para aceitar detecções do YOLO.

        Raises:
            FileNotFoundError: Se o arquivo de pesos do YOLO não existir no disco.
        """
        weights_resolved = Path(yolo_weights_path).resolve()
        if not weights_resolved.is_file():
            raise FileNotFoundError(
                f"Arquivo de pesos YOLO não encontrado: '{weights_resolved}'"
            )

        from ultralytics import SAM
        from ultralytics.models.yolo import YOLO

        self.yolo_model = YOLO(str(weights_resolved))
        self.sam_model = SAM(str(sam_weights_path))
        self.conf_threshold = conf_threshold

    @staticmethod
    def find_hole_centroids(mask: np.ndarray, min_area: int = 500) -> list[list[float]]:
        """Localiza os centroides (x, y) de buracos internos fechados na máscara.

        Utiliza análise de componentes conectados na máscara invertida, ignorando
        regiões que tocam as bordas da imagem (fundo externo) e ruídos menores
        que ``min_area``.

        Args:
            mask: Máscara binária em escala de cinza (0 ou 255).
            min_area: Área mínima em pixels para considerar uma cavidade válida.

        Returns:
            Lista de coordenadas ``[cx, cy]`` para cada buraco interno detectado.
        """
        bin_mask = (mask > 127).astype(np.uint8)
        inverted = 1 - bin_mask
        num_labels, _, stats, centroids = cv2.connectedComponentsWithStats(
            inverted, connectivity=4
        )

        h, w = bin_mask.shape
        hole_points: list[list[float]] = []
        for label_id in range(1, num_labels):
            x, y, bw, bh, area = stats[label_id]
            touches_border = (
                x <= 1 or y <= 1 or (x + bw) >= (w - 1) or (y + bh) >= (h - 1)
            )
            if not touches_border and area >= min_area:
                cx, cy = centroids[label_id]
                hole_points.append([float(cx), float(cy)])

        return hole_points

    def extract_mask(
        self,
        image_bgr: np.ndarray,
        fallback_bbox: list[float] | None = None,
        negative_points: list[list[float]] | None = None,
    ) -> tuple[np.ndarray | None, list[float] | None, float]:
        """Detecta o objeto via YOLO e extrai sua silhueta binária via SAM.

        Caso o detector não encontre o objeto com confiança acima do limiar,
        utiliza ``fallback_bbox`` (geralmente derivada do Ground Truth) como
        prompt espacial para o SAM.

        Args:
            image_bgr: Imagem de entrada no espaço de cores BGR.
            fallback_bbox: Caixa delimitadora ``[x1, y1, x2, y2]`` de reserva.
            negative_points: Pontos ``[x, y]`` marcados como fundo (label=0) para
                forçar a preservação de furos internos.

        Returns:
            Tupla contendo ``(mascara_binaria, bbox_utilizada, confianca_yolo)``.
        """
        results: Any = self.yolo_model.predict(
            source=image_bgr, conf=self.conf_threshold, verbose=False
        )

        best_conf = 0.0
        best_bbox: list[float] | None = None
        for r in results:
            if r.boxes is None:
                continue
            for box in r.boxes:
                conf = float(box.conf[0])
                if conf > best_conf:
                    best_conf = conf
                    best_bbox = box.xyxy[0].tolist()

        prompt_bbox = best_bbox if best_bbox is not None else fallback_bbox
        if prompt_bbox is None:
            return None, None, 0.0

        predict_kwargs: dict[str, Any] = {
            "source": image_bgr,
            "bboxes": [prompt_bbox],
            "verbose": False,
        }
        if negative_points:
            # Centro da bbox atua como âncora positiva (1) e os furos como negativas (0)
            cx = (prompt_bbox[0] + prompt_bbox[2]) / 2.0
            cy = (prompt_bbox[1] + prompt_bbox[3]) / 2.0
            points = [[cx, cy], *negative_points]
            labels = [1] + [0] * len(negative_points)
            predict_kwargs["points"] = [points]
            predict_kwargs["labels"] = [labels]

        sam_results: Any = self.sam_model.predict(**predict_kwargs)

        for r in sam_results:
            if r.masks is not None and len(r.masks.data) > 0:
                mask_tensor = r.masks.data[0].cpu().numpy()
                binary_mask = (mask_tensor > 0.5).astype(np.uint8) * 255
                return binary_mask, prompt_bbox, best_conf

        return None, prompt_bbox, best_conf

    def ensure_ground_truth_masks(
        self,
        real_dir: Path,
        gt_masks_dir: Path,
        status_callback: Callable[[str], None] | None = None,
        cancel_event: threading.Event | None = None,
    ) -> list[Path]:
        """Garante que todas as imagens reais possuam máscaras binárias Ground Truth em disco.

        Gera apenas as máscaras que ainda não existirem em ``gt_masks_dir``, reaproveitando
        o cache em execuções subsequentes.

        Args:
            real_dir: Diretório raiz contendo as imagens reais de referência.
            gt_masks_dir: Diretório onde as máscaras PNG são armazenadas em cache.
            status_callback: Callback opcional para informar progresso da geração de GT.
            cancel_event: Evento de threading para interromper o processo.

        Returns:
            Lista ordenada de caminhos das máscaras PNG válidas encontradas/geradas.

        Raises:
            InterruptedError: Se ``cancel_event`` for acionado durante a extração.
        """
        images = sorted(
            p
            for p in real_dir.rglob("*")
            if p.is_file() and p.suffix.lower() in SUPPORTED_IMAGE_EXTENSIONS
        )
        gt_masks_dir.mkdir(parents=True, exist_ok=True)

        generated = 0
        total = len(images)
        for idx, img_p in enumerate(images, start=1):
            if cancel_event and cancel_event.is_set():
                raise InterruptedError("CANCELLED_BY_USER")

            rel = img_p.relative_to(real_dir)
            mask_out = (gt_masks_dir / rel).with_suffix(".png")
            if mask_out.is_file():
                continue

            if status_callback:
                status_callback(f"Gerando máscara Ground Truth ({idx}/{total}): {img_p.name}")

            orig = imread_quiet(img_p)
            if orig is None:
                continue

            mask, _, _ = self.extract_mask(orig)
            if mask is None:
                logger.warning(f"Não foi possível gerar máscara GT para '{img_p.name}'.")
                continue

            mask_out.parent.mkdir(parents=True, exist_ok=True)
            cv2.imwrite(str(mask_out), mask)
            generated += 1

        if generated > 0:
            logger.info(f"{generated} máscaras Ground Truth geradas em '{gt_masks_dir}'.")

        return sorted(gt_masks_dir.rglob("*.png"))
