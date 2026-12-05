# Arquitetura do Sistema — AugmentedRealityPy

Este documento apresenta uma visão geral de como o **AugmentedRealityPy** foi estruturado, o papel de cada módulo e como preparar dados e utilizar o fluxo completo — desde a captura de vídeos até o pré-processamento, reconstrução 3D, renderização de vistas virtuais e avaliação de qualidade.

---

## 1. Visão Geral da Arquitetura

O projeto foi construído em **duas camadas desacopladas** para facilitar a manutenção, a realização de testes automatizados e o reaproveitamento do código:

1. **Camada de Processamento (`src/`):** Contém toda a lógica de visão computacional, pré-processamento de imagens, fotogrametria, renderização 3D, inteligência artificial e cálculos de métricas. Essa camada não depende da interface gráfica e pode ser executada via scripts ou testes.
2. **Camada de Interface Gráfica (`ui/`):** Desenvolvida em **Flet**, funciona como uma casca visual organizada no padrão **Page → Controller → Engine**:
   * **Pages (`ui/pages/`):** Formulários onde o usuário escolhe pastas e preenche parâmetros.
   * **Controllers (`ui/controllers/`):** Validam os campos digitados, abrem a janela de progresso/logs e executam o processamento em segundo plano (*threads*) para não travar a tela.
   * **Components (`ui/components/`):** Blocos visuais reutilizáveis (cards de seleção de pasta, diálogos de execução e barra de progresso).

### Fluxo de Dados entre os Módulos

```text
[Vídeo] ──► 1. Aquisição ──► [Frames / Fotos] ──► 2. Processamento de Imagens (Opcional)
                                    │                                │
                                    └───────────────┬────────────────┘
                                                    ▼
       ┌────────────────────────────────────────────┴────────────────────────────────────────────┐
       ▼                                                                                         ▼
3. Calibração (Opcional)                                                                  4. Reconstrução 3D
   [Parâmetros da Lente / Rig]                                                               [Malha 3D (.ply) + Poses]
                                                                                                 │
                                                                                                 ▼
7. Treinamento YOLO ──► [Pesos do Detector (.pt)] ◄────────────────────────────────────── 5. Projeção 3D
                                │                                                                │
                                └────────────────────────────────────────────────► 6. Métricas ◄─┘
                                                                                       │
                                                                                       ▼
                                                                           [Relatórios JSON e CSV]
```

---

## 2. Descrição dos Módulos

### 2.1. Aquisição (`src/acquisition/`)
* **O que faz:** Transforma vídeos (`.mp4`, `.mov`, `.avi`, etc.) em uma sequência de imagens individuais.
* **Como funciona:** Lê os metadados do vídeo (FPS original e resolução) e salva quadros em intervalos regulares de acordo com o **FPS desejado** pelo usuário. Utiliza gravação atômica (salva em arquivo temporário antes de renomear) para evitar imagens corrompidas caso o processo seja interrompido.
* **Como usar:** Informe o vídeo de entrada, a pasta de destino, o nome do projeto e a taxa de quadros por segundo (ex.: `5 FPS` extrai 5 fotos por segundo de vídeo).

### 2.2. Processamento de Imagens (`src/image_processing/`)
* **O que faz:** Aplica filtros de pré-processamento em lote nas imagens antes da calibração ou reconstrução 3D para melhorar contraste, nitidez ou reduzir ruído.
* **Como funciona:** Carrega as imagens mantendo a hierarquia de subpastas (como `esquerda/` e `direita/`), aplica sequencialmente os filtros selecionados (`grayscale`, `clahe`, `bilateral`, `gamma` e `unsharp_mask` registrados em `FILTER_REGISTRY`), grava as saídas de forma atômica e gera um manifesto JSON (`manifest.json`) com o histórico das operações aplicadas.
* **Como usar:** Selecione a pasta de origem com as imagens, a pasta de destino e marque os filtros desejados na ordem de aplicação.

### 2.3. Calibração de Câmera (`src/camera_calibration/`)
* **O que faz:** Descobre as características ópticas internas da câmera (distância focal e distorção das lentes) e, no modo estéreo, a posição física exata entre duas câmeras.
* **Como funciona:** Procura os cantos internos de um **tabuleiro de xadrez** fotografado em vários ângulos.
  * **Monocular:** Gera um arquivo `.txt` com os parâmetros no formato `OPENCV` esperado pelo COLMAP.
  * **Estéreo:** Calcula os parâmetros das câmeras esquerda e direita, a distância real entre elas (*baseline* em milímetros e metros) e exporta o arquivo `rig_config.json`.
* **Como usar:** Fotografe um tabuleiro impresso em diferentes inclinações, informe a quantidade de quinas internas (largura × altura) e o tamanho real de cada quadrado em milímetros.

### 2.4. Reconstrução 3D (`src/reconstruction/`)
* **O que faz:** Reconstrói um objeto ou cena em 3D a partir de fotografias, gerando uma nuvem de pontos e uma malha poligonal texturizada (`malha_final.ply`).
* **Como funciona:** Orquestra o motor **COLMAP** em etapas sequenciais configuradas pelo arquivo `resources/colmap_config.yaml`:
  1. *Extração de Features (SIFT)* e *Matching* entre fotos vizinhas.
  2. *Reconstrução Esparsa (SfM):* Calcula onde cada câmera estava no espaço 3D.
  3. *Ajuste de Rig (apenas no Estéreo):* Trava a distância física (*baseline*) entre as câmeras esquerda e direita para que o modelo 3D tenha **escala métrica real**.
  4. *Reconstrução Densa e Malha:* Calcula profundidade pixel a pixel (*PatchMatch*), funde os pontos (`modelo_fusionado.ply`) e gera a superfície fechada (`malha_final.ply`). Ao final, apaga arquivos temporários pesados (`dense/stereo`) para economizar espaço em disco.
* **Como usar:**
  * **Monocular:** Selecione a pasta com as fotos do objeto e a pasta de destino.
  * **Estéreo:** Selecione uma pasta raiz contendo **exatamente 2 subpastas** (ex.: `esquerda/` e `direita/`) com fotos sincronizadas e informe a distância física entre as lentes em metros.

### 2.5. Projeção 3D (`src/projection/`)
* **O que faz:** Tira "fotos virtuais" da malha 3D reconstruída exatamente dos mesmos ângulos e lentes das fotos reais originais.
* **Como funciona:** Lê os arquivos binários gerados pelo COLMAP (`cameras.bin` e `images.bin`) para recuperar a posição, rotação e campo de visão (FOV) de cada câmera. Em seguida, carrega a malha `.ply` no **PyVista** (renderização *off-screen*, sem abrir janela 3D) e salva cada vista renderizada em `.png`, mantendo a separação em `esquerda/` e `direita/` quando aplicável.
* **Como usar:** Selecione a pasta raiz de uma reconstrução concluída e a pasta de destino.

### 2.6. Métricas de Qualidade (`src/metrics/`)
* **O que faz:** Compara objetivamente cada vista renderizada (3D → 2D) com a foto real correspondente para medir o quão fiel ficou a reconstrução.
* **Como funciona:**
  1. Usa o detector **YOLO** (`yolo_best.pt`) para localizar o objeto na imagem e o modelo **SAM 2.1** para recortar sua silhueta exata (*Ground Truth* nas fotos reais fica em cache em `resources/sam_gt_cache/` para acelerar reexecuções).
  2. Executa **5 estratégias de avaliação** independentes (padrão *Strategy* em `src/metrics/strategies/`):
     * **Silhueta:** Sobreposição de área (*IoU*) e precisão das bordas externas (*Boundary F1*).
     * **Topologia:** Verifica se buracos/cavidades internas foram preservados ou fechados por erro (*Característica de Euler* e *Hole IoU*).
     * **Relevo (Normais 2.5D):** Compara a inclinação das superfícies internas para detectar amassados ou ondulações.
     * **Arestas Internas:** Mede o alinhamento de vincos, dobras e quinas internas (*Distância de Chamfer* e *Edge F1*).
     * **Textura:** Avalia nitidez estrutural (*SSIM*) e fidelidade de cores (*correlação HSV*).
* **Como usar:** Aponte para a pasta gerada pela **Projeção 3D**, a pasta com as **Fotos Reais** originais e a pasta de saída. O módulo gera os arquivos `resumo_metricas.json`, `resumo_metricas.csv` e `detalhes_por_vista.csv`.

### 2.7. Treinamento YOLO (`src/training/`)
* **O que faz:** Ensina a inteligência artificial a encontrar o seu objeto de interesse nas imagens para que o módulo de Métricas consiga recortá-lo automaticamente.
* **Como funciona:** Realiza *transfer learning* a partir de um modelo pré-treinado leve (como `yolov8n.pt` ou `yolo11n.pt`). Ao concluir o treino, salva automaticamente os logs e os melhores pesos (`yolo_best.pt`) dentro do próprio repositório (`resources/training_runs/<nome_do_projeto>`) — sem exigir escolha de pasta de destino — e, se a opção estiver marcada, copia automaticamente esse arquivo para `resources/models/yolo_best.pt`, ativando-o imediatamente no módulo de Métricas.

---

## 3. Como Preparar o Dataset no Roboflow e Treinar

### Por que precisamos de um Dataset?
O modelo base (`yolov8n.pt` / `yolo11n.pt`) já sabe reconhecer objetos genéricos do dia a dia, mas **não conhece o objeto específico do seu experimento**. Para que o módulo de Métricas recorte apenas o objeto alvo (ignorando o fundo da bancada), precisamos fornecer exemplos anotados com um retângulo (*bounding box*) ao redor do objeto.

### Passo a Passo para Criar e Exportar no Roboflow

1. **Criar Projeto:**
   * Acesse o [Roboflow](https://roboflow.com/), crie um novo projeto do tipo **Object Detection** (Detecção de Objetos) e defina o nome da classe (ex.: `caixa` ou o nome da sua peça).
2. **Enviar as Fotos:**
   * Faça o upload das fotos reais do objeto (recomendado: **30 a 100 imagens** em diferentes ângulos, distâncias e condições de iluminação).
3. **Anotar as Imagens:**
   * Abra a ferramenta de anotação (*Annotate*) e desenhe o retângulo (*bounding box*) ajustado às bordas do objeto em cada foto.
4. **Gerar Versão (*Generate*):**
   * Na aba **Versions**, divida os dados em **Train (80%)** e **Valid (20%)**.
   * *(Opcional)* Adicione etapas simples de *Data Augmentation* (como pequenas variações de brilho ou rotação) para aumentar a robustez do detector com poucas fotos.
   * Clique em **Generate** para consolidar a versão do dataset.
5. **Exportar no Formato YOLO:**
   * Clique em **Export Dataset**, escolha o formato **YOLOv8** (ou **YOLOv11**, pois ambos usam a mesma estrutura de pastas e arquivo `data.yaml`) e selecione **Download zip to computer**.
   * Extraia o arquivo `.zip` em uma pasta no seu computador.

### Estrutura do Dataset e `data.yaml`

O dataset embutido no repositório (`resources/datasets/caixa/`) utiliza a organização padrão do Ultralytics YOLO (`images/train` e `images/val`):

```text
resources/datasets/caixa/
├── data.yaml              # Arquivo principal de configuração lido pelo treinamento
├── images/
│   ├── train/             # Imagens de treino
│   └── val/               # Imagens de validação
└── labels/
    ├── train/             # Arquivos .txt de anotação correspondentes
    └── val/               # Arquivos .txt de validação
```

Exemplo do conteúdo de `data.yaml`:
```yaml
path: .
train: images/train
val: images/val

names:
  0: caixa
```

*(Nota: Caso você exporte o dataset diretamente do Roboflow no formato YOLOv8/YOLO11, onde a árvore vem como `train/images` e `valid/images` com caminhos relativos no `data.yaml`, o módulo de treinamento também aceita essa estrutura automaticamente sem precisar mover pastas.)*

Exemplo do conteúdo de um arquivo de anotação (`.txt`), onde cada linha representa um objeto com coordenadas normalizadas entre `0` e `1`:
```text
<id_da_classe> <centro_x> <centro_y> <largura> <altura>
0 0.535156 0.409179 0.153320 0.205078
```

*(Nota: Caso você tenha apenas uma pasta solta com imagens e arquivos `.txt` sem `data.yaml`, o próprio módulo de treinamento também aceita essa pasta e faz a divisão automática 80%/20%.)*

### Como Executar o Treinamento na Aplicação

1. Abra a tela **Treinamento YOLO** na aplicação.
2. Escolha a fonte dos dados:
   * Mantenha marcado **"Usar dataset padrão de referência (caixa)"** para treinar com o conjunto já embutido no repositório (`resources/datasets/caixa`); **ou**
   * Desmarque a caixa e selecione a **pasta extraída do Roboflow** (onde está o `data.yaml`).
3. Ajuste os parâmetros básicos:
   * **Modelo Base:** `yolov8n.pt` ou `yolo11n.pt` (leves, rápidos e ideais para objetos únicos).
   * **Épocas:** `50` costuma ser suficiente para datasets pequenos (30 a 100 imagens).
   * **ImgSz:** `640` (resolução padrão de entrada).
   * **Batch Size:** `16` (reduza para `8` ou `4` caso ocorra falta de memória na GPU).
4. Deixe marcada a opção **"Ativar pesos treinados no módulo de Métricas"** para que o modelo treinado seja copiado automaticamente para `resources/models/yolo_best.pt` e usado nas próximas avaliações.