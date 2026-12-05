import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from ui.controllers.acquisition_controller import (
    AcquisitionController,
    AcquisitionParams,
)
from ui.controllers.base_controller import JobContext
from ui.controllers.image_processing_controller import (
    ImageProcessingController,
    ImageProcessingParams,
)
from ui.controllers.projection_controller import ProjectionController
from ui.controllers.reconstruction_controller import (
    MonoReconstructionController,
    MonoReconstructionParams,
    StereoReconstructionController,
    StereoReconstructionParams,
)


def test_acquisition_controller_validation(
    fake_page, synthetic_video: Path, tmp_path: Path
) -> None:
    ctrl = AcquisitionController()
    ctrl.use_execution_dialog = False

    ctx_bad = JobContext(
        page=fake_page,
        selected_paths={"video": synthetic_video, "output_dir": tmp_path},
    )
    ctrl.execute(ctx_bad, AcquisitionParams(project_name="teste", fps_str="0"))
    assert len(fake_page.dialogs) == 1

    with patch(
        "ui.controllers.acquisition_controller.extract_frames_from_video",
        return_value={"success": True, "elapsed_seconds": 0.1},
    ) as mock_fn:
        ctrl.execute(ctx_bad, AcquisitionParams(project_name="teste_ok", fps_str="5"))
        for _ in range(50):
            if not ctrl.is_processing:
                break
            time.sleep(0.02)
        mock_fn.assert_called_once()


def test_image_processing_controller_validation(
    fake_page, caixa_stereo_dirs: tuple[Path, Path], tmp_path: Path
) -> None:
    left_dir, _ = caixa_stereo_dirs
    ctrl = ImageProcessingController()
    ctrl.use_execution_dialog = False

    ctx_missing = JobContext(
        page=fake_page,
        selected_paths={"img_proc_output_dir": tmp_path},
    )
    ctrl.execute(ctx_missing, ImageProcessingParams(selected_filters=["clahe"]))
    assert not ctrl.is_processing
    assert len(fake_page.dialogs) == 1

    ctx_ok = JobContext(
        page=fake_page,
        selected_paths={
            "img_proc_input_dir": left_dir,
            "img_proc_output_dir": tmp_path,
        },
    )
    mock_result = SimpleNamespace(
        processed_count=4,
        output_dir=tmp_path / "out",
        manifest_path=tmp_path / "out" / "manifest.json",
        elapsed_seconds=0.1,
    )
    with patch(
        "ui.controllers.image_processing_controller.run_image_processing",
        return_value=mock_result,
    ) as mock_proc:
        ctrl.execute(
            ctx_ok,
            ImageProcessingParams(selected_filters=["clahe"]),
        )
        for _ in range(50):
            if not ctrl.is_processing:
                break
            time.sleep(0.02)
        mock_proc.assert_called_once()


def test_reconstruction_controllers_validation(
    fake_page,
    caixa_stereo_dirs: tuple[Path, Path],
    fast_colmap_yaml: Path,
    tmp_path: Path,
) -> None:
    left_dir, _ = caixa_stereo_dirs
    caixa_root = left_dir.parent

    mono = MonoReconstructionController()
    mono.use_execution_dialog = False
    ctx_mono = JobContext(
        page=fake_page,
        selected_paths={
            "mono_rec_images": left_dir,
            "mono_rec_out": tmp_path,
            "mono_rec_config": fast_colmap_yaml,
        },
    )
    with patch(
        "ui.controllers.reconstruction_controller.run_mono_reconstruction",
        return_value={"success": True},
    ) as mock_mono:
        mono.execute(
            ctx_mono,
            MonoReconstructionParams(project_name="mono_ui", use_default_config=False),
        )
        for _ in range(50):
            if not mono.is_processing:
                break
            time.sleep(0.02)
        mock_mono.assert_called_once()

    stereo = StereoReconstructionController()
    stereo.use_execution_dialog = False
    ctx_stereo = JobContext(
        page=fake_page,
        selected_paths={
            "stereo_rec_root": caixa_root,
            "stereo_rec_out": tmp_path,
            "stereo_rec_config": fast_colmap_yaml,
        },
    )
    stereo.execute(
        ctx_stereo, StereoReconstructionParams(project_name="st_err", baseline_str="-1")
    )
    assert not stereo.is_processing

    with patch(
        "ui.controllers.reconstruction_controller.run_stereo_reconstruction",
        return_value={"success": True},
    ) as mock_st:
        stereo.execute(
            ctx_stereo,
            StereoReconstructionParams(
                project_name="st_ok", baseline_str="0.065", use_default_config=False
            ),
        )
        for _ in range(50):
            if not stereo.is_processing:
                break
            time.sleep(0.02)
        mock_st.assert_called_once()


def test_projection_controller_requires_valid_reconstruction(
    fake_page, tmp_path: Path
) -> None:
    ctrl = ProjectionController()
    ctrl.use_execution_dialog = False
    empty_rec = tmp_path / "pasta_vazia"
    empty_rec.mkdir()

    ctx = JobContext(
        page=fake_page,
        selected_paths={"reconstruction_dir": empty_rec, "projection_out": tmp_path},
    )
    ctrl.execute(ctx, "proj_invalida")
    assert not ctrl.is_processing
    assert len(fake_page.dialogs) == 1