# Arquitetura — EVA

## Visão de pacotes

```
src/eva/
├── api/         Endpoints HTTP + WebSocket. Camada fina: valida input,
│                chama o pipeline, persiste relatorio, publica alertas.
├── video/       Frame extraction (opencv) + YOLOv8 wrapper + pipeline
│                que agrega frames em um relatorio.
├── text/        Lexicon de risco + analyzer + sentimento HuggingFace
│                (lazy). Sem dependencia direta da API.
├── alerts/      Pub/sub assincrono in-memory + adapter WebSocket. Pode
│                ser trocado por Redis/Service Bus implementando o mesmo
│                contrato (`publish`, `subscribe`).
├── azure/       Protocol-types + Mock|Real factories. Demais modulos
│                falam sempre com a Protocol-interface.
├── security/    Anonimizacao (rostos e PII) + audit log JSONL.
├── storage/     Persistencia simples de relatorios em JSON.
└── schemas/     DTOs Pydantic. Unico modulo "puro" (sem efeitos).
```

## Decisões de arquitetura (ADRs leves)

### ADR-1: monólito modular Python

**Por que:** TCC. Setup, deploy e debug rápidos. FastAPI cobre HTTP +
WebSocket nativamente. Cada módulo é movível para microsserviço depois.

**Trade-off:** modelo YOLO + transformers cohabitam o mesmo processo.
Em produção, separar a inferência pesada em workers (Celery, RQ ou
Functions) é desejável.

### ADR-2: pipeline síncrono dentro de `to_thread`

**Por que:** OpenCV e ultralytics são bloqueantes. Usamos `asyncio.to_thread`
para não travar o event loop FastAPI.

**Trade-off:** consome threads do executor. Sob alta carga, prefira fila
distribuída.

### ADR-3: Protocol-types para Azure

**Por que:** mantém o mock como cidadão de primeira classe. Modo
`mock` é o default, garantindo que o repo rode sem credenciais em
qualquer máquina (importante para TCC e avaliação).

### ADR-4: AlertManager in-memory + JSONL

**Por que:** zero dependência externa para a entrega acadêmica.

**Trade-off:** alertas perdidos se o processo cair. Para piloto real,
trocar por Redis Pub/Sub ou Azure Service Bus mantendo a mesma API
(`publish/subscribe`).

### ADR-5: heurística antes de ML pesado para texto

**Por que:** padrões regex são auditáveis (auditor pode ler e revisar),
rápidos e deterministicamente reprodutíveis — propriedades exigidas em
contextos clínicos. ML entra como camada complementar (sentimento).

**Trade-off:** baixa generalização. Compensado pela disposição a falsos
positivos em prol de triagem segura.

## Pontos de extensão

| Necessidade | Onde plugar |
|-------------|-------------|
| Áudio | Criar `src/eva/audio/` espelhando `video/`. Whisper (transcrição) → analyzer de texto + features prosódicos. Roteiro: `routes_audio.py` análogo a `routes_video.py`. |
| Modelo YOLO customizado | Treinar com `scripts/train_yolo.py`, apontar `EVA_YOLO_WEIGHTS` para `best.pt`. Atualizar `MEDICAL_CLASS_HEURISTIC_MAP`. |
| NER em texto | Adicionar etapa no `text/analyzer.py` antes do lexicon (ex.: spaCy `pt_core_news_lg`). |
| Outro broker de alertas | Trocar `alerts/manager.py` por implementação Redis/Service Bus mantendo a interface. |
| Modo Azure real | `EVA_AZURE_MODE=real` + credenciais + `pip install` dos SDKs (já listados como opcionais). |
