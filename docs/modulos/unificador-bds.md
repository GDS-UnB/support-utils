# Referencia Tecnica — `unificarBDs/`

- **Objetivo:** realizar **UNION vertical** (empilhamento de linhas estilo PowerBI) entre multiplas planilhas CSV/XLSX com validacao e deduplicacao opcionais.
- **Modos de alinhamento (`unificador/schema.py`):**
  1. **`PositionalUnionPlan` (padrao da GUI):** alinha colunas estritamente por ordem (`1ª` com `1ª`, `2ª` com `2ª`), permite `[Em branco]` e escolha/renomeacao manual dos nomes finais.
  2. **`ColumnMapper` (configs CLI):** coalescencia segura de colunas sinonimas (previne `InvalidIndexError`).
- **Validadores plugaveis (`unificador/validators.py`):** `FieldValidator` + `ValidatorRegistry` com `RegexFullMatchValidator` (`re.fullmatch`, case-insensitive/sem acento), `AllowedValuesValidator` e presets (`matricula_unb_9d`, `cpf_11d`, `email_valido`, `nao_vazio`, `numerico_positivo`).
- **Confiabilidade:** leitura via `support_core` (`dtype=str`, `utf-8-sig → cp1252 → latin-1`, `,`/`;`/`\t`) e politica explicita `read_error_policy` (`interromper` | `registrar_e_continuar`).
