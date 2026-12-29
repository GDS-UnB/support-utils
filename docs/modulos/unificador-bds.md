# Referência Técnica — `src/support_utils/unifier/`

- **Objetivo:** realizar **UNION vertical** (empilhamento de linhas estilo Power BI) entre múltiplas planilhas CSV/XLSX com validação e deduplicação opcionais.
- **Modos de alinhamento (`schema.py` e `aligner.py`):**
  1. **`PositionalUnionPlan` (padrão da GUI):** alinha colunas estritamente por ordem (`1ª` com `1ª`, `2ª` com `2ª`), permite `[Em branco]` e escolha/renomeação manual dos nomes finais.
  2. **`HybridSchemaAligner` (auto-alinhamento padrão — [ADR-007](../adr/ADR-007-alinhamento-hibrido-schema-matching.md)):** combina similaridade léxica/abreviação (truncamento, contração consonantal, `JaroWinkler`, guarda numérica), perfil estatístico de conteúdo (`ColumnProfile`), veto por incompatibilidade semântica, promoção por sobreposição real de valores e atribuição ótima global 1-para-1 (Algoritmo Húngaro). Aceita aliases declarativos externos via `load_aliases_from_json`.
  3. **`ColumnMapper` (configs CLI):** coalescência segura de colunas sinônimas (previne `InvalidIndexError`).
- **Nuances importantes da implementação:**
  - Não há limite fixo de arquivos no backend nem na edição pela GUI: o Passo 1 permite **seleção cumulativa** (`Adicionar arquivos` / `Adicionar pasta` / `Limpar` e lista recolhível com remoção individual); o Passo 2 exibe paginação inline (3 arquivos por vez em `grid()` responsivo), sem coluna *Ações* — a reordenação ocorre diretamente em **`Ordem`** (alça **`⋮⋮`** *Drag-and-Drop* + `ComboBox` numérico editável), o botão **`✕`** fica fixo à direita (com **Desfazer** no topo) e **`Expandir grade`** abre o editor de 3 painéis sincronizados (`UnionGridEditorDialog`) com `ttk.Combobox` nativo nas células centrais.
  - O Passo 3 oferece deduplicação opcional (`Remover linhas duplicadas`) e conferência por coluna com revelação progressiva; a prévia atualiza automaticamente com *debounce* (`300 ms`).
  - Arquivos homônimos vindos de pastas distintas são automaticamente desambiguados por `build_unique_file_labels` (`pasta_pai/arquivo.csv`).
  - Quando uma tabela de entrada já possui a coluna `ORIGEM`, valores já preenchidos são preservados — apenas células vazias recebem o rótulo do arquivo atual.
- **Validadores plugáveis (`validators.py`):** `FieldValidator` + `ValidatorRegistry` com `RegexFullMatchValidator` (`re.fullmatch`, case-insensitive/sem acento), `AllowedValuesValidator` e presets (`matricula_unb_9d`, `cpf_11d`, `email_valido`, `nao_vazio`, `numerico_positivo`).
- **CLI unificada:** `python -m support_utils unificar --input-dir <pasta> [--config configs/unifier/default_unb.json]`.
- **Confiabilidade:** leitura via `support_utils.core.io` (`dtype=str`, `utf-8-sig → cp1252 → latin-1`, `,`/`;`/`\t`) e política explícita `read_error_policy` (`interromper` | `registrar_e_continuar`).
