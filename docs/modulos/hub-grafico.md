# Referencia Tecnica — `src/support_utils/hub/`

- **Arquitetura:** **MVP (Model-View-Presenter)** desacoplado.
  - `bootstrap_splash.py`: 100% `tkinter` stdlib (executa antes de qualquer dependencia externa).
  - `presenters/`: toda a logica de estado, validacao preventiva, workers cancelaveis e traducao de erros — testavel headless em `tests/test_hub_presenters.py`.
  - `components/`: `ErrorCard` (Nielsen #9), `ProgressPanel` (#1, #3), `HelpDialog` + `Tooltip` (#10), `PreviewTable` (#6).
  - `views/`: telas minimalistas construidas sobre `customtkinter` herdando de `BaseModuleView` (`Home`, `Pdf`, `Union`, `Reconcile`, `Approval`, `Gds`).
- **Abertura direta em aba especifica:** `python -m support_utils --aba <home|pdf|union|reconciliar|aprovar|gds>`.
