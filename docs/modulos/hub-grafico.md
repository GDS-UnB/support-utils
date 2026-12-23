# Referência Técnica — `src/support_utils/hub/`

- **Arquitetura:** **MVP (Model-View-Presenter)** desacoplado.
  - `bootstrap_splash.py`: 100% `tkinter` stdlib (executa antes de qualquer dependência externa). Na 1ª execução cria `.venv/`, instala `requirements.txt` e grava `support_utils.pth` apontando para `<repo_root>/src`. Nas execuções seguintes valida o hash `.deps_hash` e abre **offline em menos de 1 segundo**.
  - `presenters/`: toda a lógica de estado, validação preventiva, workers canceláveis e tradução de erros — testável headless em `tests/test_hub_presenters.py`.
  - `components/`: `ErrorCard` (Nielsen #9), `ProgressPanel` (#1, #3), `HelpDialog` + `Tooltip` (#10), `PreviewTable` (#6).
  - `views/`: telas minimalistas construídas sobre `customtkinter` herdando de `BaseModuleView` (`Home`, `Pdf`, `Union`, `Reconcile`, `Approval`, `Gds`), evitando duplicação de cabeçalho, cards, seletores de arquivo/pasta e tratamento de erros.
- **Abertura direta em aba específica:** `python -m support_utils --aba <home|pdf|union|reconciliar|aprovar|gds>`.
