# Referência Técnica — `src/support_utils/unifier/`

- **Objetivo:** realizar **UNION vertical** (empilhamento de linhas estilo Power BI) entre múltiplas planilhas CSV/XLSX com validação e deduplicação opcionais.
- **Modos de alinhamento (`schema.py`):**
  1. **`PositionalUnionPlan` (padrão da GUI):** alinha colunas estritamente por ordem (`1ª` com `1ª`, `2ª` com `2ª`), permite `[Em branco]` e escolha/renomeação manual dos nomes finais.
  2. **`ColumnMapper` (configs CLI):** coalescência segura de colunas sinônimas (previne `InvalidIndexError`).
- **Nuances importantes da implementação:**
  - Na grade interativa da GUI (`UnionView`), são exibidos lado a lado até **4 arquivos** (com indicador `+N arq.` para os demais); todos os arquivos selecionados continuam sendo alinhados e empilhados no plano final.
  - Quando uma tabela de entrada já possui a coluna `ORIGEM`, valores já preenchidos são preservados — apenas células vazias recebem o nome do arquivo atual.
- **Validadores plugáveis (`validators.py`):** `FieldValidator` + `ValidatorRegistry` com `RegexFullMatchValidator` (`re.fullmatch`, case-insensitive/sem acento), `AllowedValuesValidator` e presets (`matricula_unb_9d`, `cpf_11d`, `email_valido`, `nao_vazio`, `numerico_positivo`).
- **CLI unificada:** `python -m support_utils unificar --input-dir <pasta> [--config configs/unifier/default_unb.json]`.
- **Confiabilidade:** leitura via `support_utils.core.io` (`dtype=str`, `utf-8-sig → cp1252 → latin-1`, `,`/`;`/`\t`) e política explícita `read_error_policy` (`interromper` | `registrar_e_continuar`).
