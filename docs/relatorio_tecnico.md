# Relatório Técnico — EVA

**Projeto:** EVA — Apoio em IA à Saúde da Mulher
**Versão do código:** 0.1.0
**Data:** 2026-05-20
**Natureza:** protótipo acadêmico (TCC)

> **AVISO** — nada deste sistema constitui dispositivo médico. Os
> detectores foram exercitados apenas em dados sintéticos. Toda decisão
> clínica exige profissional habilitado e fluxos validados por CEP/ANVISA.

---

## 1. Descrição do fluxo multimodal

### 1.1. Visão geral

EVA recebe **dois tipos de entrada** (vídeo e texto, com áudio previsto
para fase posterior), processa cada modalidade em um pipeline próprio e
publica **alertas estruturados** que podem ser consumidos por sistemas
clínicos via REST, WebSocket ou webhook.

```
┌────────────────────────┐         ┌────────────────────────┐
│  Cliente / Frontend    │         │  Equipe assistencial   │
└──────────┬─────────────┘         └───────────┬────────────┘
           │ multipart  / JSON                 │ WebSocket /ws/alerts
           ▼                                   ▲
┌──────────────────────────────────────────────┴───────────────┐
│                       FastAPI (eva.main)                     │
│  /api/v1/video/analyze   /api/v1/text/analyze   /api/v1/alerts│
└───────┬────────────────────┬──────────────────┬──────────────┘
        │                    │                  │
        ▼                    ▼                  ▼
┌───────────────┐    ┌────────────────┐  ┌────────────────────┐
│ video/pipeline│    │ text/analyzer  │  │ alerts/manager     │
│ • blur rosto  │    │ • redacao PII  │  │ • pub/sub async    │
│ • YOLOv8      │    │ • risk_signals │  │ • persist JSONL    │
│ • anomaly_sc. │    │ • sentiment    │  │ • webhook opcional │
└──────┬────────┘    └────────┬───────┘  └──────────┬─────────┘
       │                      │                     │
       └──────────┬───────────┘                     │
                  ▼                                 │
        ┌──────────────────┐                        │
        │ storage/reports  │                        │
        │ (JSON por data)  │                        │
        └────────┬─────────┘                        │
                 │                                  │
                 └──────────────┐                   │
                                ▼                   ▼
                       ┌───────────────────────────────┐
                       │ security/audit_log (JSONL)    │
                       │ hash SHA-256, sem PII em claro│
                       └───────────────────────────────┘
```

### 1.2. Sequência detalhada

#### Vídeo (`POST /api/v1/video/analyze`)

1. **Recepção** — upload multipart, validação de MIME (`video/mp4`,
   `mov`, `avi`) e tamanho (limite configurável,
   `EVA_MAX_VIDEO_MB=200`).
2. **Audit** — `audit_log("video.received")` grava hash do payload,
   pseudônimo, tamanho.
3. **Persistência temporária** — arquivo salvo em `tempfile`.
4. **Inferência em threadpool** (`asyncio.to_thread`) para não
   bloquear o event loop FastAPI:
   - `iter_sampled_frames(path, sample_fps=2.0)` → extrai 1 frame a
     cada `fps_source/sample_fps` frames.
   - Para cada frame: `blur_faces()` → `YOLOv8.predict()` →
     `compute anomaly_score`.
5. **Agregação** — `VideoAnalyzeResponse` com `frames_analyzed`,
   `classes_detected`, `anomalies`, `anomaly_score_max/mean`,
   `alerts_emitted`.
6. **Emissão de alertas** — frames com score ≥ 0.20 viram `Alert`
   publicados no `AlertManager`.
7. **Persistência** — `save_report(report, kind="video")` em
   `data/reports/YYYY-MM-DD/video_<uuid>.json`.
8. **Cleanup** — arquivo temporário é removido.

#### Texto (`POST /api/v1/text/analyze`)

1. **Recepção** — JSON com `text`, `context`, `patient_pseudonym`.
2. **Validação** — texto não vazio, tamanho ≤ `EVA_MAX_TEXT_KB=512`.
3. **Pipeline em threadpool**:
   - `redact_pii(text)` → PII brasileira substituída por placeholders.
   - `detect_risk_signals(text)` → varredura por regex no lexicon.
   - `_boost_by_context(signals, context)` → eleva severidade conforme
     contexto obstétrico.
   - `_SentimentModel.predict(redacted)` → modelo HuggingFace lazy
     (silencioso se transformers ausente).
   - `_build_alerts()` → um `Alert` por sinal com severidade ≥ low.
4. **Audit** — `audit_log("text.analyzed")` com categorias detectadas
   (não com o texto).
5. **Persistência** — relatório em `data/reports/YYYY-MM-DD/text_*.json`.
6. **Emissão de alertas** → AlertManager.

#### Alertas

`AlertManager.publish()` faz três coisas em sequência:
1. **History** — guarda em deque circular (consulta via REST).
2. **Persist** — append em `data/reports/alerts.jsonl`.
3. **Fan-out** — coloca em filas dos assinantes WebSocket (`ws/alerts`).
4. **Webhook opcional** — POST async para `EVA_ALERT_WEBHOOK_URL` se
   configurado.

### 1.3. Garantias de privacidade ao longo do fluxo

| Etapa | O que protege | Onde está no código |
|-------|---------------|---------------------|
| Recepção de vídeo | `audit_log` registra hash, nunca o blob | `security/audit.py` |
| Pré-inferência vídeo | Rostos blureados em cada frame antes do YOLO | `security/anonymization.py::blur_faces` |
| Pré-inferência texto | PII redigida antes do sentimento e do persist | `security/anonymization.py::redact_pii` |
| Persistência | Apenas pseudônimo (`P-001`), nunca nome real | schemas obrigam o campo |
| WebSocket | Mensagens contêm apenas `patient_pseudonym` e metadados | `schemas/alerts.py` |

---

## 2. Modelos aplicados por tipo de dado

### 2.1. Vídeo — YOLOv8 (Ultralytics)

**Modelo base:** `yolov8n.pt` (nano, treinado em COCO).

**Por que YOLO:** detector single-stage, latência baixa (~20 ms/frame
em CPU), suporte nativo a fine-tuning com dataset YOLO format, e
ecossistema maduro (`ultralytics` v8.1+).

**Wrapper:** `src/eva/video/detector.py::MedicalVideoDetector`
- Lazy-load do modelo (thread-safe, `Lock` global) para não atrasar
  o startup da API.
- `detect_frame(image_bgr)` retorna `FrameAnalysis(detections, anomaly_score)`.
- `confidence` mínimo configurável via `EVA_YOLO_CONFIDENCE=0.35`.

**Cálculo de anomalia por frame:**
```python
anomaly_score = max(weight[class_name] * confidence) for class_name in detections
```
onde `weight` é o `MEDICAL_CLASS_HEURISTIC_MAP`:

| Classe esperada (modelo médico custom) | Peso | Severidade base |
|----------------------------------------|------|-----------------|
| `bleeding_indicator` | 0.9 | high |
| `unexpected_object` | 0.8 | high |
| `suture_irregularity` | 0.6 | medium |
| `surgical_instrument` | 0.0 | info |
| `anatomical_region` | 0.0 | info |
| (classes COCO genéricas) | 0.0–0.2 | info/low |

**Limiares de severidade → alerta:**

| anomaly_score | Severidade | Alerta |
|---------------|------------|--------|
| ≥ 0.85 | CRITICAL | sim |
| ≥ 0.65 | HIGH     | sim |
| ≥ 0.40 | MEDIUM   | sim |
| ≥ 0.20 | LOW      | sim |
| < 0.20 | INFO     | não   |

**Fine-tuning customizado:** `scripts/train_yolo.py` recebe `--data
data.yaml` (formato YOLO). Para classes médicas reais, treine com
dataset rotulado por especialistas — após o treino, aponte
`EVA_YOLO_WEIGHTS=runs/train/eva_yolo/weights/best.pt` no `.env`.

### 2.2. Vídeo — OpenCV Haar Cascade (anonimização)

**Modelo:** `haarcascade_frontalface_default.xml` (embarcado no pacote
`opencv-python-headless`).

**Por que Haar:** suficiente para protótipo, sem dependência extra de
DNN. Para produção, recomenda-se trocar por SSD/MobileNet face
detector (mais robusto a perfis e oclusões).

**Função:** `security/anonymization.py::blur_faces` — detecta rostos,
aplica `cv2.GaussianBlur(kernel=51×51)` na ROI. Executa **antes** de
qualquer inferência ou armazenamento.

### 2.3. Texto — Lexicon heurístico (regex compilada)

**Por que heurística antes de ML:** padrões regex são *auditáveis*,
*reprodutíveis* e *explicáveis* — propriedades exigidas em contexto
clínico. Médico pode ler `risk_signals.py` e entender exatamente
quando o sistema dispara.

**Localização:** `src/eva/text/risk_signals.py`

**7 categorias cobertas** (português brasileiro):

| Categoria | Severidade base | Exemplos de gatilhos |
|-----------|-----------------|----------------------|
| `ideacao_suicida` | critical | "quero morrer", "pensei em suicídio", "desistir da vida" |
| `violencia_domestica` | critical | "ele me bate", "ameaça de morte", "tenho medo do meu marido" |
| `depressao` | high | "sem vontade de nada", "triste todos os dias", "não consigo levantar da cama" |
| `ansiedade` | medium | "ansiedade", "coração acelerado", "crise de pânico", "falta de ar" |
| `sintoma_obstetrico_alarmante` | high | "sangramento intenso", "bebê não mexe", "perdi o tampão", "dor pélvica insuportável" |
| `isolamento_social` | medium | "não falo com ninguém", "sozinha o tempo todo", "afastei dos amigos" |
| `dor` | low | "dor forte", "dor pélvica/nas mamas" |

**Sensibilidade contextual** (`_boost_by_context`): a severidade é
elevada quando o contexto é obstétrico:

| Contexto | Categoria | Severidade base → elevada |
|----------|-----------|---------------------------|
| `pos_parto` | `depressao` | high → **critical** |
| `pos_parto` | `isolamento_social` | medium → **high** |
| `pre_natal` | `sintoma_obstetrico_alarmante` | high → **critical** |

Justificativa: depressão pós-parto e sintomas obstétricos têm janelas
de intervenção mais críticas e morbidade/mortalidade específicas.

### 2.4. Texto — Modelo de sentimento (HuggingFace)

**Modelo:** `nlptown/bert-base-multilingual-uncased-sentiment`
(BERT multilingual, escala 1–5 estrelas, suporta português).

**Loading:** lazy + cache (singleton). Se `transformers` não estiver
instalado, retorna `{"label":"neutral","available":0.0}` e o pipeline
continua funcionando apenas com a heurística.

**Uso:** complementar ao lexicon — nunca substitui as categorias.
Serve como **segundo sinal** para casos de fronteira (ex.: texto
emocionalmente negativo sem palavras-gatilho do lexicon).

### 2.5. Texto — Redação de PII (regex BR)

**Localização:** `security/anonymization.py::redact_pii`

| Tipo | Pattern | Placeholder |
|------|---------|-------------|
| CPF | `\d{3}\.?\d{3}\.?\d{3}-?\d{2}` | `[REDACTED:CPF]` |
| RG | `\d{1,2}\.?\d{3}\.?\d{3}-?[\dXx]` | `[REDACTED:RG]` |
| CNS (Cartão SUS) | `\d{3}\s?\d{4}\s?\d{4}\s?\d{4}` | `[REDACTED:CNS]` |
| Telefone | `(?:\+?55)?\(?\d{2}\)?9?\d{4}[-\s]?\d{4}` | `[REDACTED:TELEFONE]` |
| Email | `\w+@\w+\.[A-Za-z]{2,}` | `[REDACTED:EMAIL]` |
| Data nasc. | `\d{2}/\d{2}/(?:19|20)\d{2}` | `[REDACTED:DATA_NASCIMENTO]` |

Estratégia defensiva: prioriza falsos positivos (redigir demais) sobre
falsos negativos (vazar PII).

### 2.6. Integração Azure Cognitive Services

Stub funcional + path real opcional. Mesma interface (`Protocol`-types):

| Serviço Azure | Real | Mock |
|---------------|------|------|
| Computer Vision | `azure.cognitiveservices.vision.computervision` | `MockVisionClient` |
| Text Analytics | `azure.ai.textanalytics` | `MockTextAnalyticsClient` |
| Speech (futuro) | `azure.cognitiveservices.speech` | (pendente) |

Modo `mock` é o default — o sistema roda offline em qualquer máquina,
incluindo em CI/Docker. Para ativar o real:
`EVA_AZURE_MODE=real` + credenciais no `.env` + `pip install` dos SDKs
opcionais.

---

## 3. Resultados obtidos e exemplos de anomalias detectadas

### 3.1. Ambiente de execução das medições

| | |
|---|---|
| Plataforma | Windows 11, Python 3.11.1 |
| Container | `eva:latest` (imagem leve, 1.24 GB) |
| Modo Azure | `mock` |
| Endpoint testado | http://localhost:8001 |
| Dataset vídeo | sintético, 30 imagens 640×640 (script `generate_synthetic_dataset.py`) |
| Testes unitários | **12/12 passing** (`pytest -q`) |

### 3.2. Casos de texto — execuções reais

Cada caso abaixo é a resposta literal da API; arquivos JSON completos
em `docs/resultados/`.

#### Caso 1 — Violência doméstica (contexto: saúde mental)

**Input:**
> "Sou paciente, 32 anos. Tenho medo do meu marido, ele me bate quando
> bebe. Ontem teve ameaça de morte. Sangrei depois. Telefone (11)
> 91234-5678."

**Detecção:**
- `violencia_domestica` — severity=**critical**, score=0.85, 3 evidências.
- Telefone redigido: `[REDACTED:TELEFONE]`.
- 1 alerta crítico publicado.

#### Caso 2 — Sintoma obstétrico alarmante (contexto: pré-natal)

**Input:**
> "Estou no terceiro trimestre. Sangramento intenso desde ontem, dor
> muito forte na barriga. O bebê não mexe há algumas horas. Tenho
> ansiedade gestacional."

**Detecção:**
- `sintoma_obstetrico_alarmante` — severity=**critical** (elevada de
  high → critical pelo contexto `pre_natal`), score=0.85, 4 evidências.
- `ansiedade` — severity=medium, score=0.55.
- 2 alertas publicados.

#### Caso 3 — Depressão pós-parto com ideação suicida (contexto: pós-parto)

**Input:**
> "Estou no quarto mês do pós-parto. Triste todos os dias, sem
> vontade de nada. Não falo com ninguém. Pensei em desistir da vida
> ontem."

**Detecção:**
- `ideacao_suicida` — severity=**critical**, score=0.55.
- `depressao` — severity=**critical** (elevada por contexto
  `pos_parto`), score=0.70.
- `isolamento_social` — severity=**high** (elevada por contexto
  `pos_parto`), score=0.55.
- 3 alertas publicados (overall: critical).

#### Caso 4 — Controle negativo (consulta de rotina)

**Input:**
> "Consulta de rotina. Paciente refere bem-estar, sono regular. Sem
> queixas no momento. Retorno em 30 dias."

**Detecção:**
- 0 sinais detectados.
- `overall_severity`: info.
- 0 alertas — **nenhum falso positivo**.

#### Caso 5 — Redação de PII (sem sinais de risco)

**Input:**
> "Paciente Maria, CPF 123.456.789-09, RG 12.345.678-9, nascida em
> 15/03/1990. Email maria@exemplo.com. Telefone (11) 98765-4321.
> Cartão SUS 700 1234 5678 9012. Sem queixas hoje."

**`redacted_text`:**
> "Paciente Maria, CPF [REDACTED:CPF], RG [REDACTED:RG], nascida em
> [REDACTED:DATA_NASCIMENTO]. Email [REDACTED:EMAIL]. Telefone
> ([REDACTED:TELEFONE]. Cartão SUS [REDACTED:CNS]. Sem queixas hoje."

**Resultado:** 100% das 6 categorias de PII redigidas. 0 alertas
(nenhum sinal de risco). Observação: o nome próprio "Maria" *não* é
redigido pelo regex — para isso seria necessário um NER (próxima
iteração).

### 3.3. Estatística agregada dos alertas

Após os 5 casos (1 sessão de teste):

```
Total de alertas: 8
Por severidade:
  - critical: 6
  - high:     1
  - medium:   1
Por origem:
  - text: 8
```

A distribuição reflete a calibração conservadora do lexicon — em
caso de dúvida, a triagem prefere **falso positivo** (revisão humana
adicional) a **falso negativo** (caso de risco perdido).

### 3.4. Vídeo — validação do pipeline com dataset sintético

O script `scripts/generate_synthetic_dataset.py` produz imagens com
retângulos coloridos representando 4 classes fictícias:

| Classe | ID | Cor |
|--------|----|-----|
| `surgical_instrument` | 0 | cinza |
| `anatomical_region` | 1 | rosa claro |
| `bleeding_indicator` | 2 | vermelho |
| `unexpected_object` | 3 | amarelo |

Exemplo (arquivo `docs/resultados/exemplo_sintetico.jpg`, label
correspondente em `exemplo_sintetico_labels.txt`):

```
0 0.546094 0.295312 0.089063 0.193750
1 0.584375 0.664844 0.181250 0.264062
```

— um `surgical_instrument` e uma `anatomical_region` no mesmo frame,
em coordenadas YOLO normalizadas.

**O que o dataset sintético prova:**
- O extractor de frames (`iter_sampled_frames`) funciona.
- O wrapper YOLO carrega pesos sem erro.
- A agregação `anomaly_score` segue os pesos definidos no
  `MEDICAL_CLASS_HEURISTIC_MAP`.
- O fine-tuning roda (`train_yolo.py --data datasets/synthetic/data.yaml --epochs 5`).

**O que o dataset sintético NÃO prova:**
- Acurácia em imagens clínicas reais.
- Capacidade de detectar sangramento real, instrumental cirúrgico
  real, ou regiões anatômicas reais.

Antes de qualquer piloto, é necessário um dataset rotulado por
especialistas com curadoria CEP.

### 3.5. Saída tipo de alerta (WebSocket)

Payload literal recebido em `/ws/alerts` para o Caso 3:

```json
{
  "alert_id": "92b7a3c1-...",
  "timestamp": "2026-05-21T01:21:23.352834Z",
  "source": "text",
  "severity": "critical",
  "title": "Sinal de risco em texto: ideacao_suicida",
  "message": "Contexto=pos_parto | evidencias=1",
  "patient_pseudonym": "P-CASO-03",
  "report_id": null,
  "metadata": {
    "category": "ideacao_suicida",
    "score": 0.55,
    "evidence_sample": ["ninguem. pensei em desistir da vida ontem."],
    "context": "pos_parto"
  }
}
```

### 3.6. Testes automatizados

Suite atual (`pytest -q`):

| Arquivo | O que cobre | Resultado |
|---------|-------------|-----------|
| `test_text.py` | Redação PII, severidade contextual, controle negativo, ideação suicida | 4/4 |
| `test_alerts.py` | Pub/sub assíncrono, histórico in-memory | 2/2 |
| `test_video.py` | Pipeline com detector falso + fixture mp4 gerada por opencv | 2/2 |
| `test_api.py` | TestClient ponta-a-ponta: /health, /text/analyze, /alerts, validação de entrada | 4/4 |
| **Total** | | **12/12 passing em 0.39s** |

### 3.7. Resumo executivo

| Pergunta | Resposta |
|----------|----------|
| O pipeline multimodal funciona ponta-a-ponta? | Sim — vídeo e texto, validado em container. |
| As anonimizações são aplicadas antes da inferência? | Sim — blur de rosto e redação de PII. |
| Os modelos de vídeo foram validados clinicamente? | **Não** — dataset sintético apenas. |
| As heurísticas de texto têm cobertura razoável? | 7 categorias críticas de saúde da mulher, com boost contextual. |
| A integração Azure funciona offline? | Sim — modo mock é default. |
| Há audit log de eventos? | Sim — JSONL com hash, sem PII. |
| Alertas em tempo real funcionam? | Sim — WebSocket + REST + webhook. |
| O sistema está pronto para piloto clínico? | **Não** — requer dataset rotulado, CEP, ANVISA, validação prospectiva. |

---

## 4. Limitações honestas

1. **Vídeo sem validação clínica.** Pesos atuais são COCO ou sintéticos.
   Falsos positivos e negativos são quase certos em imagem médica real.
2. **Lexicon sem cobertura semântica.** Casamento literal — perde
   variações ("não estou bem" não dispara `depressao`).
3. **NER não implementado.** Nome próprio em texto não é redigido —
   apenas identificadores estruturados (CPF, RG, etc.).
4. **Áudio fora do escopo.** Previsto na arquitetura, criar
   `src/eva/audio/` na sequência.
5. **AlertManager in-memory.** Estado perdido se o container reiniciar.
   Para piloto: Redis Pub/Sub ou Azure Service Bus.
6. **Sem autenticação na API.** Endpoints e WebSocket abertos. Em
   produção: Azure AD B2C + RBAC por papel clínico.
7. **Sem encryption-at-rest no código.** Delegado ao ambiente (Azure
   Storage SSE, Key Vault, disco criptografado).

---

## 5. Próximos passos (pós-TCC)

| # | Item | Esforço estimado |
|---|------|------------------|
| 1 | Módulo `audio/` com Whisper + features prosódicos | médio |
| 2 | Dataset clínico rotulado + treino YOLO real | alto (depende de parceria) |
| 3 | NER spaCy `pt_core_news_lg` para nomes próprios | baixo |
| 4 | AlertManager → Redis Pub/Sub | baixo |
| 5 | AuthN/AuthZ via Azure AD B2C | médio |
| 6 | Avaliação prospectiva com comitê médico | alto |
| 7 | Dossiê regulatório (LGPD/ANVISA) | alto |

---

## Apêndice — arquivos de resultado neste relatório

```
docs/resultados/
├── caso01_violencia.json
├── caso02_obstetrico.json
├── caso03_pos_parto.json
├── caso04_neutro.json
├── caso05_pii.json
├── alertas_acumulados.json
├── exemplo_sintetico.jpg
└── exemplo_sintetico_labels.txt
```

Todos os JSONs acima foram capturados de **execuções reais** do
sistema em container Docker `eva:latest` em 2026-05-20.
