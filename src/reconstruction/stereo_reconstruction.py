import json
import logging
import shutil
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from src.formats import SUPPORTED_IMAGE_EXTENSIONS
from src.reconstruction.utils.colmap_cli_builder import ColmapCommandBuilder
from src.reconstruction.utils.pipeline_runner import (
    PipelineStep,
    load_colmap_yaml_config,
    run_reconstruction_pipeline,
)
from src.utils.cleanup import remove_intermediate_stereo_files

logger = logging.getLogger(__name__)

# Nomes comuns reconhecidos para preservar o mapeamento semântico quando o usuário
# nomear explicitamente as subpastas (ex.: 'esquerda'/'direita' ou 'left'/'right').
_LEFT_NAMES = frozenset({"esquerda", "left", "esq", "cam_l", "cam_left"})
_RIGHT_NAMES = frozenset({"direita", "right", "dir", "cam_r", "cam_right"})


def _list_supported_images(folder: Path) -> list[Path]:
    """Lista ordenadamente todas as imagens válidas dentro de um diretório.

    Filtra apenas arquivos regulares cuja extensão pertença ao conjunto
    SUPPORTED_IMAGE_EXTENSIONS (ex.: .jpg, .png), ignorando arquivos ocultos
    ou metadados do sistema operacional (como .DS_Store ou Thumbs.db).

    Args:
        folder: Diretório onde as imagens serão buscadas.

    Returns:
        Lista ordenada de objetos Path apontando para cada imagem encontrada.
    """
    return sorted(
        p
        for p in folder.iterdir()
        if p.is_file() and p.suffix.lower() in SUPPORTED_IMAGE_EXTENSIONS
    )


def resolve_stereo_subfolders(stereo_root_dir: Path) -> tuple[Path, Path]:
    """Localiza e valida automaticamente as 2 subpastas de câmeras dentro da pasta raiz.

    Regras de resolução:
        1. Busca subdiretórios imediatos da pasta raiz, ignorando pastas ocultas ('.*').
        2. Exige que existam exatamente 2 subpastas.
        3. Caso uma das pastas tenha nome explícito de lado ('esquerda'/'direita',
           'left'/'right', etc.), respeita essa atribuição. Caso contrário (ex.: 'cam_0'
           e 'cam_1'), atribui a primeira em ordem alfabética como esquerda e a segunda
           como direita — uma vez que a baseline do rig é simétrica em escala.
        4. Verifica se ambas as subpastas possuem imagens suportadas e em igual número.

    Args:
        stereo_root_dir: Diretório raiz selecionado pelo usuário contendo as 2 subpastas.

    Returns:
        Tupla (left_dir, right_dir) com os caminhos validados de cada câmera.

    Raises:
        FileNotFoundError: Se a pasta raiz informada não existir.
        ValueError: Se a pasta raiz não contiver exatamente 2 subpastas ou se a
            contagem de imagens entre elas for vazia ou divergente.
    """
    if not stereo_root_dir.is_dir():
        raise FileNotFoundError(
            f"Pasta raiz estéreo não encontrada: '{stereo_root_dir}'"
        )

    # Lista apenas diretórios visíveis de primeiro nível
    subdirs = sorted(
        d
        for d in stereo_root_dir.iterdir()
        if d.is_dir() and not d.name.startswith(".")
    )
    if len(subdirs) != 2:
        raise ValueError(
            f"A pasta selecionada deve conter exatamente 2 subpastas (encontradas: {len(subdirs)})."
        )

    first, second = subdirs[0], subdirs[1]
    first_low, second_low = first.name.lower(), second.name.lower()

    # Preserva o lado semântico se o usuário nomeou as pastas; caso contrário usa ordem alfabética
    if first_low in _RIGHT_NAMES or second_low in _LEFT_NAMES:
        left_dir, right_dir = second, first
    else:
        left_dir, right_dir = first, second

    # Valida que ambos os lados possuem o mesmo número de frames sincronizados
    left_imgs = _list_supported_images(left_dir)
    right_imgs = _list_supported_images(right_dir)
    if not left_imgs or len(left_imgs) != len(right_imgs):
        raise ValueError(
            f"As subpastas '{left_dir.name}' ({len(left_imgs)} fotos) e "
            f"'{right_dir.name}' ({len(right_imgs)} fotos) devem ter a mesma quantidade não-nula de imagens."
        )

    return left_dir, right_dir


def _prepare_stereo_workspace(
    left_dir: Path, right_dir: Path, merged_images_dir: Path
) -> None:
    """Organiza os pares de imagens esquerda/direita no workspace padronizado do COLMAP.

    Cria as subpastas 'images/esquerda' e 'images/direita' dentro do projeto de saída
    e copia as imagens de cada câmera preservando seus nomes originais. Essa estrutura
    padronizada permite que o COLMAP ('single_camera_per_folder=1') atribua modelos
    intrínsecos distintos para cada sensor e vincule os prefixos no 'rig_config.json'.

    Args:
        left_dir: Diretório de origem das imagens da câmera esquerda.
        right_dir: Diretório de origem das imagens da câmera direita.
        merged_images_dir: Diretório 'images/' dentro da pasta do projeto COLMAP.

    Raises:
        ValueError: Se alguma pasta estiver vazia ou tiver quantidade diferente de imagens.
    """
    out_left = merged_images_dir / "esquerda"
    out_right = merged_images_dir / "direita"
    out_left.mkdir(parents=True, exist_ok=True)
    out_right.mkdir(parents=True, exist_ok=True)

    left_files = _list_supported_images(left_dir)
    right_files = _list_supported_images(right_dir)
    if not left_files or len(left_files) != len(right_files):
        raise ValueError(
            f"As pastas '{left_dir.name}' ({len(left_files)}) e '{right_dir.name}' ({len(right_files)}) "
            "devem ter a mesma quantidade não-nula de imagens."
        )

    for src_l, src_r in zip(left_files, right_files, strict=True):
        shutil.copy2(src_l, out_left / src_l.name)
        shutil.copy2(src_r, out_right / src_r.name)


def _generate_stereo_rig_json(output_project_dir: Path, baseline_meters: float) -> Path:
    """Gera o arquivo 'rig_config.json' descrevendo a geometria rígida entre as câmeras.

    Define a câmera 'direita/' como sensor de referência ('ref_sensor: True') e posiciona
    a câmera 'esquerda/' deslocada pela distância 'baseline_meters' ao longo do eixo X,
    sem rotação relativa (quatérnio identidade [1, 0, 0, 0]). Esse arquivo impõe a
    escala métrica real durante o 'rig_configurator' e o 'bundle_adjuster' do COLMAP.

    Args:
        output_project_dir: Diretório raiz do projeto de reconstrução.
        baseline_meters: Distância física entre os centros ópticos das câmeras, em metros.

    Returns:
        Caminho do arquivo 'rig_config.json' gerado em disco.
    """
    output_project_dir.mkdir(parents=True, exist_ok=True)
    rig_file = output_project_dir / "rig_config.json"

    rig_data = [
        {
            "cameras": [
                {
                    "image_prefix": "direita/",
                    "ref_sensor": True,
                },
                {
                    "image_prefix": "esquerda/",
                    "cam_from_rig_translation": [float(baseline_meters), 0.0, 0.0],
                    "cam_from_rig_rotation": [1.0, 0.0, 0.0, 0.0],
                },
            ]
        }
    ]
    rig_file.write_text(json.dumps(rig_data, indent=4), encoding="utf-8")
    return rig_file


def run_stereo_reconstruction(
    left_dir: Path | None = None,
    right_dir: Path | None = None,
    output_project_dir: Path | None = None,
    baseline_meters: float | None = None,
    config_path: Path | None = None,
    rig_config_path: Path | None = None,
    colmap_executable: str = "colmap",
    progress_callback: Callable[[float | None, str], None] | None = None,
    cancel_event: threading.Event | None = None,
    stereo_root_dir: Path | None = None,
) -> dict[str, Any]:
    """Executa o pipeline completo de reconstrução 3D estéreo com ajuste de rig via COLMAP.

    Aceita tanto uma pasta raiz contendo 2 subpastas ('stereo_root_dir', modo automático)
    quanto os dois diretórios explícitos ('left_dir' e 'right_dir'). Executa as 9 etapas
    do COLMAP: extração de features, matching sequencial, SfM esparso, configuração do
    rig estéreo, bundle adjustment com escala métrica, retificação de imagens, estéreo
    denso (PatchMatch), fusão de nuvem de pontos e geração de malha triangular (Poisson).

    Args:
        left_dir: Diretório opcional das imagens da câmera esquerda.
        right_dir: Diretório opcional das imagens da câmera direita.
        output_project_dir: Diretório raiz onde o projeto COLMAP será gerado.
        baseline_meters: Distância entre câmeras em metros (usada se rig_config_path for None).
        config_path: Caminho opcional para um arquivo YAML customizado do COLMAP.
        rig_config_path: Caminho opcional para um arquivo rig_config.json pré-existente.
        colmap_executable: Nome ou caminho do executável CLI do COLMAP.
        progress_callback: Função opcional para reportar progresso à interface gráfica.
        cancel_event: Evento de threading monitorado para interromper o processo.
        stereo_root_dir: Pasta raiz contendo exatamente 2 subpastas de imagens estéreo.

    Returns:
        Dicionário contendo 'success', 'output_dir', 'elapsed_seconds' e 'step_timings'.

    Raises:
        ValueError: Se output_project_dir não for informado ou as pastas de entrada forem inválidas.
        FileNotFoundError: Se os diretórios de entrada não existirem no disco.
        RuntimeError: Se o COLMAP falhar ao conectar as câmeras ou otimizar o rig.
    """
    if output_project_dir is None:
        raise ValueError("O diretório de saída (output_project_dir) é obrigatório.")

    # Resolve as pastas esquerda/direita a partir da pasta raiz ou dos argumentos diretos
    if stereo_root_dir is not None:
        resolved_left, resolved_right = resolve_stereo_subfolders(stereo_root_dir)
    elif left_dir is not None and right_dir is not None:
        if not left_dir.is_dir() or not right_dir.is_dir():
            raise FileNotFoundError(
                "Diretórios esquerdo e direito são obrigatórios para reconstrução estéreo."
            )
        resolved_left, resolved_right = left_dir, right_dir
    else:
        raise ValueError(
            "Informe 'stereo_root_dir' ou ambas as pastas 'left_dir' e 'right_dir'."
        )

    output_project_dir.mkdir(parents=True, exist_ok=True)
    cfg = load_colmap_yaml_config(output_project_dir, config_path=config_path)

    # Copia os pares de imagens para images/esquerda e images/direita no projeto
    merged_images_dir = output_project_dir / "images"
    _prepare_stereo_workspace(resolved_left, resolved_right, merged_images_dir)

    # Estrutura padrão de diretórios do workspace COLMAP
    db_path = output_project_dir / "database.db"
    sparse_dir = output_project_dir / "sparse"
    sparse_rigged_init = sparse_dir / "0_rigged"
    sparse_rig_final = sparse_dir / "rig"
    dense_dir = output_project_dir / "dense"

    sparse_dir.mkdir(exist_ok=True)
    sparse_rigged_init.mkdir(exist_ok=True)
    sparse_rig_final.mkdir(exist_ok=True)
    dense_dir.mkdir(exist_ok=True)

    cli = ColmapCommandBuilder(colmap_executable=colmap_executable)

    def _verify_sparse() -> None:
        if not (sparse_dir / "0").exists():
            raise RuntimeError("Falha no Mapper: Câmeras não conectaram.")

    def _verify_rig_final() -> None:
        if not (sparse_rig_final / "cameras.bin").exists():
            raise RuntimeError("Falha na otimização do Rig: Modelo final não gerado.")

    # Etapas 1 a 3: Extração SIFT (1 câmera por subpasta), matching e SfM inicial
    steps: list[PipelineStep] = [
        PipelineStep(
            "Extração de Features (Estéreo)",
            cli.build(
                "feature_extractor",
                {
                    **cfg.get("feature_extractor", {}),
                    "database_path": db_path,
                    "image_path": merged_images_dir,
                    "ImageReader.single_camera_per_folder": True,
                    "ImageReader.camera_model": "OPENCV",
                },
            ),
        ),
        PipelineStep(
            "Matcher Sequencial",
            cli.build(
                "sequential_matcher",
                {**cfg.get("sequential_matcher", {}), "database_path": db_path},
            ),
        ),
        PipelineStep(
            "Reconstrução Esparsa (Inicial)",
            cli.build(
                "mapper",
                {
                    **cfg.get("mapper", {}),
                    "database_path": db_path,
                    "image_path": merged_images_dir,
                    "output_path": sparse_dir,
                },
            ),
            post_check=_verify_sparse,
        ),
    ]

    # Define o arquivo rig_config.json (externo ou gerado a partir da baseline informada)
    effective_rig_path: Path | None = None
    if rig_config_path is not None and Path(rig_config_path).is_file():
        effective_rig_path = Path(rig_config_path)
    elif baseline_meters is not None and baseline_meters > 0:
        effective_rig_path = _generate_stereo_rig_json(
            output_project_dir, baseline_meters
        )

    # Etapas 4 e 5: Aplica restrição rígida do rig estéreo e refina poses em escala real
    active_sparse = sparse_dir / "0"
    if effective_rig_path is not None:
        steps.extend(
            [
                PipelineStep(
                    "Configuração do Rig",
                    cli.build(
                        "rig_configurator",
                        {
                            "database_path": db_path,
                            "input_path": sparse_dir / "0",
                            "rig_config_path": effective_rig_path,
                            "output_path": sparse_rigged_init,
                        },
                    ),
                ),
                PipelineStep(
                    "Ajuste de Bundle (Escala Real)",
                    cli.build(
                        "bundle_adjuster",
                        {
                            **cfg.get("bundle_adjuster", {}),
                            "input_path": sparse_rigged_init,
                            "output_path": sparse_rig_final,
                            "BundleAdjustment.refine_rig_from_world": False,
                            "BundleAdjustment.refine_sensor_from_rig": False,
                        },
                    ),
                    post_check=_verify_rig_final,
                ),
            ]
        )
        active_sparse = sparse_rig_final

    # Etapas 6 a 9: Retificação, PatchMatch Stereo, Fusão PLY e Reconstrução Poisson
    steps.extend(
        [
            PipelineStep(
                "Retificação de Imagens",
                cli.build(
                    "image_undistorter",
                    {
                        **cfg.get("image_undistorter", {}),
                        "image_path": merged_images_dir,
                        "input_path": active_sparse,
                        "output_path": dense_dir,
                        "output_type": "COLMAP",
                    },
                ),
            ),
            PipelineStep(
                "Estéreo Patch Match",
                cli.build(
                    "patch_match_stereo",
                    {**cfg.get("patch_match_stereo", {}), "workspace_path": dense_dir},
                ),
            ),
            PipelineStep(
                "Fusão (Point Cloud)",
                cli.build(
                    "stereo_fusion",
                    {
                        **cfg.get("stereo_fusion", {}),
                        "workspace_path": dense_dir,
                        "output_path": dense_dir / "modelo_fusionado.ply",
                    },
                ),
            ),
            PipelineStep(
                "Geração de Malha (Poisson)",
                cli.build(
                    "poisson_mesher",
                    {
                        **cfg.get("poisson_mesher", {}),
                        "input_path": dense_dir / "modelo_fusionado.ply",
                        "output_path": dense_dir / "malha_final.ply",
                    },
                ),
            ),
        ]
    )

    return run_reconstruction_pipeline(
        pipeline_name=f"Reconstrução Estéreo ({output_project_dir.name})",
        steps=steps,
        project_dir=output_project_dir,
        progress_callback=progress_callback,
        cancel_event=cancel_event,
        cleanup_fn=remove_intermediate_stereo_files,
    )
