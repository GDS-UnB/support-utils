# Referencia Tecnica — `src/support_utils/reconciler/`

- **Objetivo:** reconciliacao multi-sinal agnostica a dominio usando `MultiKeyBlocker` (bigramas + indices hash), regras `R0`–`R9`, protecao anti-colisao e aplicacao controlada de decisoes sobre tabela base.
- **Arquitetura atual:**
  - `StringSimilarityBackend(Protocol)` em `normalizers.py` desacopla `RapidFuzz`.
  - `DefaultInactiveRecordMatcher` indexado em O(1).
  - `engine.py` decomposto em metodos de baixa complexidade cognitiva com `itertuples`, `on_progress` e `cancel_event`.
  - `exporters.py` reutiliza `StyledExcelWriter.style_worksheet` de `support_utils.core.io`.
  - `applier.py` (`ReviewDecisionApplier`): aplica aprovacoes em lote e decisoes manuais sobre a tabela base original, bloqueando dupla aprovacao conflitante e gerando `Auditoria_Alteracoes`. Na GUI (`ApprovalView`), `ApprovalPresenter.filter_decisions` (filtros, busca e paginacao) e `get_decision_detail` alimentam a lista nativa *in-place* $O(1)$ e o pop-up comparativo Original × Proposta (`DecisionDetailDialog`) com navegacao sequencial e atalho para o Fechamento GDS. `ReconcileView` expoe nome editavel do relatorio e botao `Limpar` na `Lista Oficial`.
- **CLI unificada:** `python -m support_utils reconciliar --aplicar-revisao <relatorio.xlsx> --base <tabela.csv> --chave-base matricula --atualizar-colunas NotaFinal=nota_parcial_10`.
- **Configs e presets:** `configs/reconciler/`.
- **Detalhes algorítmicos:** consulte [`reconciliador-algoritmos.md`](reconciliador-algoritmos.md).
