from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import flet as ft

from ui.pages.acquisition_page import create_extract_frames_page
from ui.pages.calibration_page import (
    create_mono_calibration_page,
    create_stereo_calibration_page,
)
from ui.pages.home_page import create_home_page
from ui.pages.hub_page import create_generic_hub_page
from ui.pages.image_processing_page import create_image_processing_page
from ui.pages.metrics_page import create_metrics_page
from ui.pages.projection_page import create_projection_page
from ui.pages.reconstruction_page import (
    create_mono_reconstruction_page,
    create_stereo_reconstruction_page,
)
from ui.pages.training_page import create_training_page


@dataclass(frozen=True)
class ModuleOption:
    """Representa uma sub-ferramenta dentro de um módulo de hub."""

    id: str
    title: str
    description: str
    icon: ft.IconData
    route_key: str
    builder: Callable[[ft.Page, dict[str, Any]], ft.Container]


@dataclass(frozen=True)
class ModuleDefinition:
    """Registro central de um módulo principal da aplicação."""

    id: str
    title: str
    description: str
    icon: ft.IconData
    route_key: str
    builder: Callable[..., ft.Container]
    options: list[ModuleOption] = field(default_factory=list)


def _hub_builder(
    title: str,
    subtitle: str,
    main_icon: ft.IconData,
    options: list[ModuleOption],
) -> Callable[[ft.Page, dict[str, Any], Callable[[str], None]], ft.Container]:
    def _build(
        page: ft.Page,
        selected_paths: dict[str, Any],
        on_navigate: Callable[[str], None],
    ) -> ft.Container:
        return create_generic_hub_page(
            page=page,
            selected_paths=selected_paths,
            on_navigate=on_navigate,
            main_icon=main_icon,
            title=title,
            subtitle=subtitle,
            options=options,
        )

    return _build


_CALIBRATION_OPTIONS: list[ModuleOption] = [
    ModuleOption(
        id="mono_calibration",
        title="Calibração Monocular",
        description="Cálculo de matriz intrínseca (fx, fy, cx, cy) e distorção de lente.",
        icon=ft.Icons.PHOTO_CAMERA_ROUNDED,
        route_key="mono_calibration",
        builder=create_mono_calibration_page,
    ),
    ModuleOption(
        id="stereo_calibration",
        title="Calibração Estéreo",
        description="Extrínsecos (R, T), baseline métrica e rig_config.json para par estéreo.",
        icon=ft.Icons.JOIN_INNER_ROUNDED,
        route_key="stereo_calibration",
        builder=create_stereo_calibration_page,
    ),
]

_RECONSTRUCTION_OPTIONS: list[ModuleOption] = [
    ModuleOption(
        id="mono_reconstruction",
        title="Reconstrução Monocular",
        description="Pipeline SfM COLMAP para câmera única em movimento.",
        icon=ft.Icons.PHOTO_CAMERA_ROUNDED,
        route_key="mono_reconstruction",
        builder=create_mono_reconstruction_page,
    ),
    ModuleOption(
        id="stereo_reconstruction",
        title="Reconstrução Estéreo",
        description="Reconstrução densa utilizando par estéreo com rig.",
        icon=ft.Icons.JOIN_INNER_ROUNDED,
        route_key="stereo_reconstruction",
        builder=create_stereo_reconstruction_page,
    ),
]

MODULE_REGISTRY: list[ModuleDefinition] = [
    ModuleDefinition(
        id="acquisition",
        title="Aquisição",
        description="Extração de frames e amostragem temporal de vídeos.",
        icon=ft.Icons.THEATERS_ROUNDED,
        route_key="acquisition",
        builder=create_extract_frames_page,
    ),
    ModuleDefinition(
        id="image_processing",
        title="Processamento de Imagens",
        description="Aplicação de filtros de contraste, nitidez, exposição e redução de ruído.",
        icon=ft.Icons.AUTO_FIX_HIGH_ROUNDED,
        route_key="image_processing",
        builder=create_image_processing_page,
    ),
    ModuleDefinition(
        id="calibration",
        title="Calibração de Câmera",
        description="Estimação de intrínsecos, distorção e geometria estéreo via tabuleiro.",
        icon=ft.Icons.CENTER_FOCUS_STRONG_ROUNDED,
        route_key="calibration",
        builder=_hub_builder(
            title="Calibração de Câmera",
            subtitle="Calibre parâmetros ópticos individuais ou de pares estéreo",
            main_icon=ft.Icons.CENTER_FOCUS_STRONG_ROUNDED,
            options=_CALIBRATION_OPTIONS,
        ),
        options=_CALIBRATION_OPTIONS,
    ),
    ModuleDefinition(
        id="reconstruction",
        title="Reconstrução 3D",
        description="Pipelines de reconstrução Monocular (SfM) e Estéreo via COLMAP.",
        icon=ft.Icons.VIEW_IN_AR_ROUNDED,
        route_key="reconstruction",
        builder=_hub_builder(
            title="Reconstrução 3D",
            subtitle="Gere nuvens de pontos e malhas a partir de imagens",
            main_icon=ft.Icons.VIEW_IN_AR_ROUNDED,
            options=_RECONSTRUCTION_OPTIONS,
        ),
        options=_RECONSTRUCTION_OPTIONS,
    ),
    ModuleDefinition(
        id="projection",
        title="Projeção 3D",
        description="Renderização de vistas sintéticas a partir da reconstrução 3D.",
        icon=ft.Icons.CAMERA_ROUNDED,
        route_key="projection",
        builder=create_projection_page,
    ),
    ModuleDefinition(
        id="metrics",
        title="Métricas de Qualidade",
        description="Validação geométrica, topológica e visual das projeções 3D.",
        icon=ft.Icons.ANALYTICS_ROUNDED,
        route_key="metrics",
        builder=create_metrics_page,
    ),
    ModuleDefinition(
        id="training",
        title="Treinamento YOLO",
        description="Treine detectores customizados ou regenere os pesos do objeto de teste.",
        icon=ft.Icons.MODEL_TRAINING_ROUNDED,
        route_key="training",
        builder=create_training_page,
    ),
]


def _build_home(
    page: ft.Page,
    selected_paths: dict[str, Any],
    on_navigate: Callable[[str], None],
) -> ft.Container:
    return create_home_page(
        page=page,
        selected_paths=selected_paths,
        on_navigate=on_navigate,
        modules=MODULE_REGISTRY,
    )


def get_all_routes() -> dict[str, dict[str, Any]]:
    """Constrói o mapa completo de rotas da aplicação a partir de MODULE_REGISTRY."""
    routes: dict[str, dict[str, Any]] = {
        "home": {
            "title": "Módulos",
            "builder": _build_home,
            "is_hub": True,
        }
    }

    for mod in MODULE_REGISTRY:
        is_hub = len(mod.options) > 0
        routes[mod.route_key] = {
            "title": mod.title,
            "builder": mod.builder,
            "is_hub": is_hub,
        }
        for opt in mod.options:
            routes[opt.route_key] = {
                "title": opt.title,
                "builder": opt.builder,
                "is_hub": False,
            }

    return routes


def resolve_parent_route(current_route: str) -> str | None:
    """Determina a rota pai correspondente à tela atual para navegação de retorno."""
    if not current_route or current_route == "home":
        return None

    for mod in MODULE_REGISTRY:
        if current_route == mod.route_key:
            return "home"
        for opt in mod.options:
            if current_route == opt.route_key:
                return mod.route_key

    return "home"
