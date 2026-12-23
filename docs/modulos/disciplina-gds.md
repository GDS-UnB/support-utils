# Referencia Tecnica — `src/support_utils/workflows/disciplina_gds/`

- **Objetivo:** isolar as regras especificas da Disciplina GDS (UnB) fora dos modulos genericos, disponibilizando recursos **independentes** (sem pipeline sequencial rigida).
- **Componentes:**
  - `grading.py`: `UnbGradingPolicy` (`SS >= 9.0`, `MS >= 7.0`, `MM >= 5.0`, `MI >= 3.0`, `II >= 0.1`, `SR = 0.0` ou `freq < 75%`), `BoundaryRoundingPolicy` (`Decimal` exato, tolerancia padrao `0.1` nas 4 fronteiras `3.0`, `5.0`, `7.0`, `9.0` com guarda `freq >= 75%` e `nota > 0`), `convert_grade_scale` e `detect_probable_0_100_scale`.
  - `facade.py`: `DisciplinaClosingFacade` (`preview_closing`, `apply_closing` com exclusoes manuais, `export_closing` com aba `Auditoria_Fechamento`).
  - `presets.py`: presets independentes para PDF SIGAA, Eventos PowerBI e SR × Metabase.
- **CLI unificada:** `python -m support_utils gds --input <notas.csv> [--scale-mode converter_0_100_para_0_10] [--preview-only]`.
