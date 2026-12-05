import flet as ft

from ui.app_layout import create_app_layout
from ui.registry import MODULE_REGISTRY, resolve_parent_route
from ui.router import ROUTE_REGISTRY, build_page_view


def test_registry_and_parent_routes() -> None:
    expected_routes = {
        "home",
        "acquisition",
        "image_processing",
        "calibration",
        "mono_calibration",
        "stereo_calibration",
        "reconstruction",
        "mono_reconstruction",
        "stereo_reconstruction",
        "projection",
        "metrics",
        "training",
    }
    assert expected_routes <= set(ROUTE_REGISTRY.keys())
    assert len(MODULE_REGISTRY) == 7

    assert resolve_parent_route("home") is None
    assert resolve_parent_route("acquisition") == "home"
    assert resolve_parent_route("image_processing") == "home"
    assert resolve_parent_route("calibration") == "home"
    assert resolve_parent_route("mono_calibration") == "calibration"
    assert resolve_parent_route("stereo_calibration") == "calibration"
    assert resolve_parent_route("reconstruction") == "home"
    assert resolve_parent_route("mono_reconstruction") == "reconstruction"
    assert resolve_parent_route("stereo_reconstruction") == "reconstruction"
    assert resolve_parent_route("projection") == "home"


def test_all_pages_render_without_error(fake_page) -> None:
    selected_paths = {}
    for route_key in ROUTE_REGISTRY:
        view = build_page_view(
            route_key=route_key,
            page=fake_page,
            selected_paths=selected_paths,
            on_navigate=lambda _: None,
        )
        assert isinstance(view, ft.Control)

    invalid_view = build_page_view(
        "rota_inexistente", fake_page, selected_paths, lambda _: None
    )
    assert isinstance(invalid_view, ft.Container)


def test_app_layout_construction(fake_page) -> None:
    layout = create_app_layout(fake_page, {})
    assert isinstance(layout, ft.Container)
    assert callable(fake_page.on_keyboard_event)
