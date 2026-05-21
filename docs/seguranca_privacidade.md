# Segurança e Privacidade — EVA

## 1. Premissas

- Dados processados aqui são **dados sensíveis de saúde** sob a LGPD
  (art. 5º, II) e equivalentes (HIPAA PHI fora do Brasil).
- O protótipo opera com **pseudônimos**, nunca com nome real. A geração
  do pseudônimo é responsabilidade do sistema fonte (prontuário).
- Toda execução assume **supervisão humana**. Nada aqui automatiza
  decisões clínicas.

## 2. Anonimização em código

| Onde | Como | Arquivo |
|------|------|---------|
| Rostos em frames | Haar cascade → Gaussian blur antes de inferência e antes de gravar qualquer artefato | `src/eva/security/anonymization.py` |
| PII em texto | Regex para CPF, RG, CNS, telefone, e-mail, data nascimento → `[REDACTED:TIPO]` | `src/eva/security/anonymization.py` |
| Audit log | Apenas hash SHA-256 (16 hex) do payload + metadados não-sensíveis | `src/eva/security/audit.py` |

## 3. Anonimização *fora* do código (responsabilidade do ambiente)

| Necessidade | Onde resolver |
|-------------|---------------|
| Encryption at rest | Azure Storage SSE / disco LUKS / Bitlocker |
| Encryption in transit | TLS 1.2+ via reverse proxy (Nginx, App Service) |
| Gerência de segredos | Azure Key Vault — NUNCA `.env` em produção |
| Controle de acesso | Azure AD B2C + RBAC por papel clínico |
| Retenção / descarte | Política documentada + job de purga |
| Backup criptografado | Azure Backup / GFS rotation |
| LGPD — eliminação | Endpoint admin (não incluso) para remover pseudônimo + dados |

## 4. Audit log

`audit.log` é JSONL append-only. Cada linha é um evento:

```json
{
  "ts": "2026-05-19T10:05:30Z",
  "event": "video.received",
  "patient_pseudonym": "P-001",
  "payload_hash": "ab12cd34...",
  "extra": {"context": "cirurgia_ginecologica", "size_bytes": 4192836}
}
```

Eventos atuais: `video.received`, `text.analyzed`, `alert.published`.

Para produção, encaminhe o JSONL para um sink imutável (Azure Monitor,
Log Analytics) com retenção mínima de 6 anos (CFM 1.821/2007 para
prontuários médicos eletrônicos).

## 5. Análise de risco rápida (OWASP-ish)

| Risco | Mitigação no código |
|-------|---------------------|
| Upload de arquivo gigante (DoS) | Limite `EVA_MAX_VIDEO_MB`, validação de tamanho antes de salvar |
| Upload de tipo arbitrário | Allowlist de MIME + sufixo |
| Injeção via texto livre | Resposta sempre serializada com Pydantic (sem template render) |
| Vazamento de PII em log | Redação centralizada antes do `audit_log` |
| Modelo lento bloqueando event loop | Inferência via `asyncio.to_thread` |
| WebSocket sem auth | **Pendência conhecida** — adicionar token JWT antes de produção |

## 6. Conformidade — pendências antes de qualquer piloto

- [ ] Aprovação CEP da instituição (Resolução CNS 466/2012).
- [ ] DPIA (relatório de impacto à proteção de dados) sob LGPD art. 38.
- [ ] Contrato com Azure incluindo cláusulas LGPD/ENS.
- [ ] Plano de resposta a incidente (notificação ANPD em 2 dias úteis).
- [ ] Termo de consentimento informado específico para o uso de IA.
