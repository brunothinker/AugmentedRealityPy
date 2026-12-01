import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from src.reconstruction.mono_reconstruction import run_mono_reconstruction
from src.reconstruction.stereo_reconstruction import (
    resolve_stereo_subfolders,
    run_stereo_reconstruction,
)
from src.reconstruction.utils.pipeline_runner import resolve_default_config_path
from ui.components.execution_dialog import ExecutionDialog
from ui.controllers.base_controller import BaseController, JobContext


@dataclass(frozen=True)
class MonoReconstructionParams:
    """Parâmetros coletados na tela de reconstrução monocular.

    Attributes:
        project_name: Nome do projeto/subpasta de saída.
        use_default_config: Indica se deve usar resources/colmap_config.yaml.
    """

    project_name: str
    use_default_config: bool = True


@dataclass(frozen=True)
class StereoReconstructionParams:
    """Parâmetros coletados na tela de reconstrução estéreo.

    Attributes:
        project_name: Nome do projeto/subpasta de saída.
        baseline_str: Distância entre câmeras em metros informada como texto.
        use_default_config: Indica se deve usar resources/colmap_config.yaml.
    """

    project_name: str
    baseline_str: str
    use_default_config: bool = True


class _BaseReconstructionController(BaseController):
    """Classe base com utilitários compartilhados pelos controllers de reconstrução 3D."""

    def _build_progress_cb(
        self,
        dialog: ExecutionDialog | None,
        cancel_event: threading.Event,
    ) -> Callable[[float | None, str], None] | None:
        """Cria um callback de progresso protegido contra cancelamento para o diálogo."""
        if dialog is None:
            return None
        return self.make_checked_status_progress(dialog.update_progress, cancel_event)

    def _resolve_config_path(
        self,
        ctx: JobContext,
        use_default_config: bool,
        custom_path_key: str,
    ) -> tuple[bool, Path | None]:
        """Resolve e valida o arquivo YAML de configuração (padrão ou customizado)."""
        if use_default_config:
            default_cfg = resolve_default_config_path()
            if not default_cfg.is_file():
                self.show_toast(
                    ctx.page,
                    f"Arquivo de configuração padrão não encontrado: '{default_cfg}'",
                    True,
                )
                return False, None
            return True, default_cfg

        custom_cfg = self.validate_path_exists(
            ctx.page,
            ctx.selected_paths.get(custom_path_key),
            "Selecione um arquivo de configuração YAML válido!",
        )
        if not custom_cfg or not custom_cfg.is_file():
            return False, None
        return True, custom_cfg


class MonoReconstructionController(_BaseReconstructionController):
    """Controller responsável pelo pipeline de reconstrução 3D monocular."""

    dialog_title = "Reconstrução Monocular 3D"
    running_msg = "Iniciando reconstrução monocular (COLMAP)..."
    success_msg = "Reconstrução Monocular concluída com sucesso!"
    fail_msg = "Falha na reconstrução monocular."
    cancel_msg = "⚠️ Reconstrução Monocular cancelada. Pasta de saída removida."

    def validate_and_prepare(
        self, ctx: JobContext, params: MonoReconstructionParams | str
    ) -> dict[str, Any] | None:
        """Valida entradas, destino e arquivo YAML para reconstrução monocular.

        Args:
            ctx: Contexto da interface contendo os caminhos selecionados.
            params: Parâmetros da reconstrução monocular.

        Returns:
            Plano de execução com images_dir, out_dir e config_path, ou None se inválido.
        """
        if isinstance(params, str):
            raw_name = params
            use_default = True
        else:
            raw_name = params.project_name
            use_default = params.use_default_config

        proj_name = self.validate_project_name(ctx.page, raw_name)
        if not proj_name:
            return None

        images_dir = self.validate_path_exists(
            ctx.page,
            ctx.selected_paths.get("mono_rec_images"),
            "Selecione a pasta com as imagens de entrada!",
        )
        if not images_dir:
            return None

        out_dir = self.validate_required_output_dir(
            ctx.page,
            ctx.selected_paths.get("mono_rec_out"),
            folder_name=proj_name,
        )
        if not out_dir:
            return None

        ok_cfg, config_path = self._resolve_config_path(
            ctx, use_default, "mono_rec_config"
        )
        if not ok_cfg:
            return None

        return {
            "images_dir": images_dir,
            "out_dir": out_dir,
            "config_path": config_path,
        }

    def run_engine(
        self,
        plan: dict[str, Any],
        dialog: ExecutionDialog | None,
        cancel_event: threading.Event,
    ) -> dict[str, Any]:
        """Executa o pipeline monocular COLMAP em segundo plano.

        Args:
            plan: Dicionário validado por validate_and_prepare.
            dialog: Diálogo modal de acompanhamento da execução.
            cancel_event: Evento de threading para cancelamento.

        Returns:
            Dicionário com métricas e status retornados por run_mono_reconstruction.
        """
        return run_mono_reconstruction(
            frames_dir=plan["images_dir"],
            output_project_dir=plan["out_dir"],
            config_path=plan.get("config_path"),
            progress_callback=self._build_progress_cb(dialog, cancel_event),
            cancel_event=cancel_event,
        )


class StereoReconstructionController(_BaseReconstructionController):
    """Controller responsável pelo pipeline de reconstrução 3D estéreo."""

    dialog_title = "Reconstrução Estéreo 3D"
    running_msg = "Iniciando pipeline de reconstrução estéreo..."
    success_msg = "Reconstrução Estéreo concluída com sucesso!"
    fail_msg = "Falha na reconstrução estéreo."
    cancel_msg = "⚠️ Reconstrução Estéreo cancelada. Diretório de saída limpo."

    def validate_and_prepare(
        self, ctx: JobContext, params: StereoReconstructionParams
    ) -> dict[str, Any] | None:
        """Valida pasta raiz (2 subpastas), baseline, destino e YAML para reconstrução estéreo.

        Args:
            ctx: Contexto da interface contendo os caminhos selecionados.
            params: Parâmetros da reconstrução estéreo.

        Returns:
            Plano de execução com in_dir, left_dir, right_dir, out_dir, baseline e
            config_path, ou None caso alguma validação falhe.
        """
        proj_name = self.validate_project_name(ctx.page, params.project_name)
        if not proj_name:
            return None

        # Verifica se a pasta raiz do par estéreo foi selecionada e existe
        stereo_root_dir = self.validate_path_exists(
            ctx.page,
            ctx.selected_paths.get("stereo_rec_root"),
            "Selecione a pasta raiz contendo as 2 subpastas do par estéreo!",
        )
        if not stereo_root_dir:
            return None

        # Detecta e valida automaticamente as 2 subpastas de imagens dentro da raiz
        try:
            cam_left_dir, cam_right_dir = resolve_stereo_subfolders(stereo_root_dir)
        except (FileNotFoundError, ValueError) as exc:
            self.show_toast(ctx.page, str(exc), True)
            return None

        # Valida o valor numérico da baseline em metros
        try:
            baseline = float(params.baseline_str.replace(",", "."))
            if baseline <= 0:
                raise ValueError
        except ValueError:
            self.show_toast(
                ctx.page,
                "Informe um valor positivo para a baseline (metros)!",
                True,
            )
            return None

        out_dir = self.validate_required_output_dir(
            ctx.page,
            ctx.selected_paths.get("stereo_rec_out"),
            folder_name=proj_name,
        )
        if not out_dir:
            return None

        ok_cfg, config_path = self._resolve_config_path(
            ctx, params.use_default_config, "stereo_rec_config"
        )
        if not ok_cfg:
            return None

        return {
            "in_dir": stereo_root_dir,
            "left_dir": cam_left_dir,
            "right_dir": cam_right_dir,
            "out_dir": out_dir,
            "baseline": baseline,
            "config_path": config_path,
        }

    def run_engine(
        self,
        plan: dict[str, Any],
        dialog: ExecutionDialog | None,
        cancel_event: threading.Event,
    ) -> dict[str, Any]:
        """Executa o pipeline estéreo COLMAP em segundo plano.

        Args:
            plan: Dicionário validado por validate_and_prepare.
            dialog: Diálogo modal de acompanhamento da execução.
            cancel_event: Evento de threading para cancelamento.

        Returns:
            Dicionário com métricas e status retornados por run_stereo_reconstruction.
        """
        return run_stereo_reconstruction(
            left_dir=plan["left_dir"],
            right_dir=plan["right_dir"],
            output_project_dir=plan["out_dir"],
            baseline_meters=plan["baseline"],
            config_path=plan.get("config_path"),
            progress_callback=self._build_progress_cb(dialog, cancel_event),
            cancel_event=cancel_event,
        )
