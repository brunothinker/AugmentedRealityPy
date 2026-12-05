# AugmentedRealityPy

Plataforma modular em Python para fotogrametria, renderização de vistas sintéticas e avaliação quantitativa 3D → 2D, projetada para transformar vídeos e conjuntos de imagens em modelos tridimensionais (3D) via **COLMAP**, **PyVista**, **YOLOv8/YOLO11** e **SAM 2.1**, com interface gráfica desktop em **Flet**.

---

## Módulos Ativos

1. **Aquisição (`src/acquisition/`):** Extração e amostragem temporal configurável de *frames* a partir de arquivos de vídeo.
2. **Processamento de Imagens (`src/image_processing/`):** Aplicação em lote de filtros de pré-processamento (`grayscale`, `clahe`, `bilateral`, `gamma` e `unsharp_mask`) com rastreabilidade via `manifest.json`.
3. **Calibração de Câmera (`src/camera_calibration/`):** Estimação de parâmetros intrínsecos monoculares e geometria epipolar estéreo (`rig_config.json`) via tabuleiro de xadrez.
4. **Reconstrução 3D (`src/reconstruction/`):** Pipelines automatizados do motor **COLMAP** para reconstrução Monocular (SfM) e Estéreo (com *rig bundle adjustment* e escala métrica real).
5. **Projeção 3D (`src/projection/`):** Renderização off-screen de vistas sintéticas alinhadas às poses das câmeras calibradas a partir da pasta raiz da reconstrução.
6. **Métricas de Qualidade (`src/metrics/`):** Avaliação quantitativa das projeções 3D em relação às fotos reais combinando **YOLO** + **SAM 2.1** e 5 estratégias geométricas e visuais (Silhueta, Topologia, Normais 2.5D, Arestas Internas e Textura).
7. **Treinamento YOLO (`src/training/`):** *Transfer learning* para detectores customizados ou regeneração dos pesos do objeto de referência (`resources/models/yolo_best.pt`).

---

## Estrutura do Projeto

```text
├── resources/
│   ├── colmap_config.yaml      # Parâmetros padrão do pipeline COLMAP
│   ├── datasets/caixa/         # Dataset anotado de referência para treino YOLO
│   ├── models/                 # Pesos ativos (yolo_best.pt / sam2.1_b.pt)
│   └── sample_data/caixa/      # Conjunto de imagens estéreo de exemplo
├── src/
│   ├── acquisition/            # Extração de frames de vídeo
│   ├── camera_calibration/     # Calibração monocular e estéreo
│   ├── image_processing/       # Filtros em lote, manifesto e escrita atômica
│   ├── metrics/                # Estratégias de avaliação e extrator YOLO/SAM
│   ├── projection/             # Leitura de binários COLMAP e renderização PyVista
│   ├── reconstruction/         # Pipelines COLMAP Monocular e Estéreo
│   ├── training/               # Preparação de dataset e treino YOLO
│   ├── utils/                  # Cronometragem, limpeza segura e progresso
│   └── formats.py              # Extensões suportadas
├── ui/
│   ├── components/             # Scaffold de páginas, diálogos e seletores de I/O
│   ├── controllers/            # Validação e execução em background
│   ├── pages/                  # Telas da aplicação
│   ├── app_layout.py           # Moldura principal e navegação
│   ├── registry.py             # Registro central de módulos e rotas
│   └── router.py               # Resolução de views
├── ARCHITECTURE.md             # Documentação detalhada da arquitetura e fluxo
├── main.py                     # Ponto de entrada da aplicação (GUI)
└── requirements.txt            # Dependências Python
```

---

## Preparação do Ambiente (Conda)

```bash
conda create -n condaVenv python=3.12 -y
conda activate condaVenv
conda install -c conda-forge colmap=3.12.6 -y
pip install -r requirements.txt
```

---

## Execução

```bash
python main.py
```