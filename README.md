# EVA — Apoio em IA à Saúde da Mulher

Protótipo acadêmico de pipeline multimodal de IA para apoio à saúde da mulher.
Processa vídeo (cirurgias, consultas) e texto (transcrições, notas clínicas)
para sinalizar padrões anômalos e gerar alertas para a equipe assistencial.

> **AVISO IMPORTANTE — uso acadêmico**
>
> Este código é um protótipo de TCC/pesquisa. **Nenhum dos detectores foi
> validado clinicamente.** Os modelos YOLOv8 entregues usam dataset sintético
> apenas para validar o pipeline. Os classificadores de texto usam heurísticas
> e modelos pré-treinados genéricos. **Não use em decisões clínicas reais sem:**
>
> 1. Dataset rotulado por especialistas e revisão por comitê de ética (CEP).
> 2. Validação prospectiva com métricas de sensibilidade/especificidade.
> 3. Aprovação regulatória (ANVISA, LGPD para dados de saúde).
> 4. Supervisão humana de profissional habilitado em todo alerta.

## Arquitetura

```
                    ┌─────────────────┐
   vídeo  ─────────►│                 │
                    │    FastAPI      │◄────► WebSocket (alertas em tempo real)
   texto  ─────────►│  (src/eva/api)  │
                    │                 │────► JSON logs / relatórios
                    └────────┬────────┘
                             │
              ┌──────────────┼──────────────┐
              ▼              ▼              ▼
         ┌────────┐     ┌────────┐    ┌────────────┐
         │ video/ │     │ text/  │    │  alerts/   │
         │ YOLOv8 │     │ NLP    │    │  manager   │
         └───┬────┘     └───┬────┘    └─────┬──────┘
             │              │               │
             └──────┬───────┴───────────────┘
                    ▼
              ┌──────────┐       ┌──────────────┐
              │ security │       │   azure/     │
              │ (anonim.)│       │ (stubs/mock) │
              └──────────┘       └──────────────┘
```

## Estrutura do repositório

| Pasta | Responsabilidade |
|-------|------------------|
| `src/eva/api/`        | Endpoints FastAPI, WebSocket, validação de upload |
| `src/eva/video/`      | Extração de frames + detecção YOLOv8 + agregação |
| `src/eva/text/`       | Análise de risco em transcrições/notas clínicas |
| `src/eva/alerts/`     | Pub/sub de alertas, severidade, persistência |
| `src/eva/azure/`      | Stubs com a mesma interface do Azure Cognitive Services |
| `src/eva/security/`   | Anonimização (blur de rostos, redação de PII) e audit log |
| `src/eva/storage/`    | Persistência de relatórios em JSON |
| `src/eva/schemas/`    | Schemas Pydantic (DTOs) |
| `scripts/`            | Treino YOLO, geração de dataset sintético, demo |
| `tests/`              | Testes unitários e fixtures |
| `examples/`           | Exemplos de entrada/saída em JSON |
| `docs/`               | Relatório técnico, arquitetura, segurança |

## Como rodar

Há dois caminhos: **Docker** (recomendado para demo/avaliação) e **local**.

### Caminho A — Docker (mais simples)

Pré-requisito: Docker Desktop rodando.

```powershell
# Imagem leve (~1.2 GB, sem torch/YOLO). API + texto + alertas funcionam.
docker compose up -d eva-api

# Se a porta 8000 estiver ocupada, mude:
$env:EVA_HOST_PORT="8001"; docker compose up -d eva-api

# Logs em tempo real
docker compose logs -f eva-api

# Parar
docker compose down

# Rodar pytest dentro do container
docker compose run --rm eva-tests
```

Para a **versão completa** com torch+ultralytics (~5 GB, 10-20 min de build,
necessária para o endpoint de vídeo):

```powershell
$env:INSTALL_ML="true"; docker compose build eva-api
$env:INSTALL_ML="true"; docker compose up -d eva-api
```

Acesse http://localhost:8000/docs (ou a porta que você setou).

### Caminho B — Local (sem Docker)

#### 1. Instalar dependências

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# Opção 1: leve (~300 MB, sem torch/YOLO)
pip install -r requirements-core.txt

# Opção 2: completa (~3 GB)
pip install -r requirements.txt
```

### 2. Gerar dataset sintético (uma vez)

```powershell
python scripts/generate_synthetic_dataset.py --output datasets/synthetic --num-images 200
```

### 3. (Opcional) Treinar YOLOv8 no dataset sintético

```powershell
python scripts/train_yolo.py --data datasets/synthetic/data.yaml --epochs 20
```

> Se você pular o treino, a API usa `yolov8n.pt` (COCO) e o pipeline continua
> funcionando — apenas as classes detectadas serão as do COCO, não as médicas.

### 4. Subir a API

```powershell
copy .env.example .env
$env:PYTHONPATH = "src"
uvicorn eva.main:app --reload --port 8000
```

Abra http://localhost:8000/docs para o Swagger.

### 5. Rodar a demo end-to-end

```powershell
python scripts/run_demo.py
```

Envia um vídeo e um texto de exemplo, abre uma conexão WebSocket e imprime os
alertas em tempo real.

## Exemplos de uso

### Análise de vídeo

```powershell
curl -X POST "http://localhost:8000/api/v1/video/analyze" `
  -F "file=@examples/sample_clip.mp4" `
  -F "context=cirurgia_ginecologica" `
  -F "patient_pseudonym=P-001"
```

Resposta abreviada:

```json
{
  "report_id": "...",
  "anomalies": [
    {"frame": 42, "class": "bleeding_indicator", "confidence": 0.78}
  ],
  "alerts_emitted": 1
}
```

Veja `examples/` para inputs e outputs completos.

## Relatório técnico (PDF)

Versão completa em `docs/relatorio_tecnico.md` + `docs/relatorio_tecnico.pdf`.

Para regenerar o PDF a partir do Markdown:

```powershell
.\.venv\Scripts\Activate.ps1
python scripts/export_pdf.py docs/relatorio_tecnico.md --title "Relatorio Tecnico - EVA"
```

Funciona com Edge ou Chrome (já vem no Windows). Sem pandoc/LaTeX.

## Privacidade & segurança

- **PII em texto**: regex para CPF/RG/CNS/telefone e NER opcional antes do log.
- **Rostos em vídeo**: Haar cascade do OpenCV aplica blur antes de qualquer
  armazenamento.
- **Pseudonimização**: a API exige `patient_pseudonym`, nunca nome real.
- **Audit log**: todas as inferências e alertas são registrados com timestamp,
  hash do input e severidade.
- **Encryption-at-rest**: deve ser garantida pelo sistema de arquivos / cloud,
  fora do escopo do código (ver `docs/seguranca_privacidade.md`).

## Limitações conhecidas (TCC)

- YOLOv8 customizado treinado em dataset **sintético** — serve só para validar
  o pipeline. Para uso real é preciso dataset rotulado por médicos.
- Análise de áudio **não está nesta versão** (módulo previsto, fora do escopo
  desta entrega).
- Azure entra como **stub**. A interface real está pronta — basta credenciais
  e remover o flag `EVA_AZURE_MODE=mock`.
- Detecção de "violência doméstica" / "automutilação" via vídeo é
  intencionalmente conservadora e **não** entrega classificadores nessas
  categorias além do scaffold — isso exige cuidado clínico-ético adicional.

## Licença

Uso acadêmico. Sem garantias. Veja `LICENSE`.
