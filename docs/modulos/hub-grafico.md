# Referência Técnica — `src/support_utils/hub/`

- **Arquitetura:** **MVP (Model-View-Presenter)** desacoplado.
  - `bootstrap_splash.py`: 100% `tkinter` stdlib (executa antes de qualquer dependência externa). Na 1ª execução cria `.venv/`, instala `requirements.txt` e grava `support_utils.pth` apontando para `<repo_root>/src`. Nas execuções seguintes valida o hash `.deps_hash` e abre **offline em menos de 1 segundo**.
  - `presenters/`: toda a lógica de estado, validação preventiva, `TaskRunner` (`run_queued_thread` + `run_in_process`), `DecisionDetail` e tradução de erros — testável headless em `tests/test_hub_presenters.py`.
  - `presenters/workers.py`: workers pickláveis de nível de módulo (zero import de GUI) para isolamento de CPU/GIL via `multiprocessing` (`spawn`) conforme a [ADR-006](../adr/ADR-006-isolamento-processos-fila-hub.md).
  - `components/`: `ErrorCard` (Nielsen #9), `ProgressPanel` animado em modo indeterminado/determinado com *coalescing* (#1, #3), `HelpDialog` + `Tooltip` (#10), `PreviewTable` (#6), `UnionGridEditorDialog` (editor expandido em 3 painéis sincronizados: `Ordem + Nome final` fixos à esquerda, todos os arquivos com scroll H no centro, botão `✕` fixo à direita e `RowDragController` `⋮⋮`) e `DecisionDetailDialog` (inspeção comparativa Original × Proposta com ações rápidas na tela de Aprovação).
  - `views/`: telas minimalistas construídas sobre `customtkinter` herdando de `BaseModuleView` (`Home`, `Pdf`, `Union`, `Reconcile`, `Approval`, `Gds`), centralizando `run_background_task` (polling seguro sob demanda de 50 ms na thread principal), cabeçalho, cards, seletores e tratamento de erros.
  - **Destaque de UX nas telas:**
    - `UnionView`: sem coluna *Ações*; reordenação híbrida na própria coluna **`Ordem`** (alça universal **`⋮⋮`** *Drag-and-Drop* + `ComboBox` numérico editável `1..N`), botão **`✕`** discreto fixo à direita em layout `grid()` responsivo (nunca ocultado ao redimensionar), histórico **Desfazer**, paginação inline (`◀ / ▶` de 3 em 3 arquivos) e botão **Expandir grade** para inspecionar todos os arquivos simultaneamente.
    - `ReconcileView`: `? Ajuda` e tooltips detalhando **Priorizar apenas candidatos ativos** e **Usar preset Disciplina GDS** (sincronizando visualmente a trava de candidatos ativos quando o preset está marcado).
    - `ApprovalView`: botão **`?`** à esquerda de **Aprovar** abrindo `DecisionDetailDialog` com comparação lado a lado e prévia `valor atual → valor proposto`.
- **Abertura direta em aba específica:** `python -m support_utils --aba <home|pdf|union|reconciliar|aprovar|gds>`.
