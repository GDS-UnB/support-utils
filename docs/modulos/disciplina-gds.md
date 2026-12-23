# Referência Técnica — `src/support_utils/workflows/disciplina_gds/`

- **Objetivo:** isolar as regras específicas da Disciplina GDS (UnB) fora dos módulos genéricos, disponibilizando recursos **independentes** (sem pipeline sequencial rígida).
- **Componentes:**
  - `grading.py`: `UnbGradingPolicy` (`SS >= 9.0`, `MS >= 7.0`, `MM >= 5.0`, `MI >= 3.0`, `II >= 0.1`, `SR = 0.0` ou `freq < 75%`), `BoundaryRoundingPolicy` (`Decimal` exato, tolerância padrão `0.1` nas 4 fronteiras `3.0`, `5.0`, `7.0`, `9.0` com guarda `freq >= 75%` e `nota > 0`), `convert_grade_scale` e `detect_probable_0_100_scale`.
  - `facade.py`: `DisciplinaClosingFacade` (`preview_closing`, `apply_closing` com exclusões manuais, `export_closing` com aba `Auditoria_Fechamento`).
  - `presets.py`: presets independentes para PDF SIGAA, Eventos Power BI e SR × Metabase.
- **Modos de escala (`scale_mode`):**
  - `manter_0_10` *(padrão)*: mantém notas na escala `0–10` e exibe alerta automático na GUI se detectar valores `> 10`.
  - `converter_0_100_para_0_10`: divide notas por `10` com precisão `Decimal` antes de aplicar menções e arredondamentos.
  - `manter_0_100`: avalia fronteiras na escala `0–10` internamente e preserva a exibição final em `0–100`.
- **CLI unificada:** `python -m support_utils gds --input <notas.csv> [--scale-mode converter_0_100_para_0_10] [--preview-only]`.
