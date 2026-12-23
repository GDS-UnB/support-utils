# ADR-004: Isolamento das Regras da Disciplina GDS em `workflows/disciplina_gds/`

- **Status:** Aceita
- **Data:** 2026-12-19

## Contexto
A rotina de fechamento da Disciplina GDS (UnB) exige regras muito especificas: conversao opcional `0–100 → 0–10`, escala oficial de mencoes UnB (`SS/MS/MM/MI/II/SR`), frequencia minima `75%` e arredondamento condicional de `x` decimos (padrao `0.1`) nas fronteiras de mencao. Embutir essas regras no `modulo-reconciliacao` ou `unificarBDs` quebraria a generalidade dos modulos.

## Decisao
Criar a camada separada `workflows/disciplina_gds/` contendo `GradingPolicy`, `RoundingPolicy` (com `decimal.Decimal` exato), `DisciplinaClosingFacade` e presets independentes. No Hub Grafico, ela aparece em secao propria com **recursos independentes** (nao pipeline estrita obrigatoria).

## Consequencias
- **Positivas:** modulos genericos permanecem reutilizaveis por qualquer equipe; regras academicas ficam isoladas, auditaveis e facilmente substituiveis.
- **Negativas:** adiciona um pacote extra pequeno na raiz (`workflows/`).

> **Nota histórica:** os caminhos originais foram unificados sob `src/support_utils/workflows/disciplina_gds/` conforme a [ADR-005](ADR-005-layout-src-pacote-unico.md).
