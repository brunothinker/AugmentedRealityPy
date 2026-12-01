# AugmentedRealityPy

Plataforma modular em Python para fotogrametria e renderização de vistas sintéticas, projetada para transformar vídeos e conjuntos de imagens em modelos tridimensionais (3D) via **COLMAP** e **PyVista**, com interface gráfica desktop em **Flet**.

---

## Módulos Ativos

1. **Aquisição (`src/acquisition/`):** Extração e amostragem temporal configurável de *frames* a partir de arquivos de vídeo.
2. **Reconstrução 3D (`src/reconstruction/`):** Pipelines automatizados do motor **COLMAP** para reconstrução Monocular (SfM) e Estéreo (com *rig bundle adjustment*).
3. **Projeção 3D (`src/projection/`):** Renderização off-screen de vistas sintéticas alinhadas às poses das câmeras calibradas a partir da pasta raiz da reconstrução.

---

## Estrutura do Projeto

```text
├── resources/
│   └── colmap_config.yaml   # Parâmetros padrão do pipeline COLMAP
├── src/
│   ├── acquisition/         # Extração de frames de vídeo
│   ├── projection/          # Leitura de binários COLMAP e renderização PyVista
│   ├── reconstruction/      # Pipelines COLMAP Monocular e Estéreo
│   ├── utils/               # Cronometragem, limpeza segura e progresso
│   └── formats.py           # Extensões suportadas
├── ui/
│   ├── components/          # Scaffold de páginas, diálogos e seletores de I/O
│   ├── controllers/         # Validação e execução em background
│   ├── pages/               # Telas da aplicação
│   ├── app_layout.py        # Moldura principal e navegação
│   ├── registry.py          # Registro central de módulos e rotas
│   └── router.py            # Resolução de views
├── main.py                  # Ponto de entrada da aplicação (GUI)
└── requirements.txt         # Dependências Python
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
