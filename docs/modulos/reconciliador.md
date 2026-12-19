# Referencia Tecnica — `modulo-reconciliacao/`

- **Objetivo:** reconciliacao multi-sinal agnostica a dominio usando `MultiKeyBlocker` (bigramas + indices hash), regras `R0`–`R9`, protecao anti-colisao e aplicacao controlada de decisoes sobre tabela base.
- **Evolucoes recentes:**
  - `StringSimilarityBackend(Protocol)` em `reconciliador/normalizers.py` desacopla `RapidFuzz`.
  - `DefaultInactiveRecordMatcher` indexado em $O(1)$.
  - `reconciliador/engine.py` usa `itertuples` + `on_progress` + `cancel_event`.
  - `reconciliador/applier.py` (`ReviewDecisionApplier`): aplica aprovacoes em lote e decisoes manuais sobre a tabela base original, bloqueando dupla aprovacao conflitante e gerando `Auditoria_Alteracoes`.
- **CLI secundaria:** `reconciliar.py --aplicar-revisao <relatorio.xlsx> --base <tabela.csv> --chave-base matricula --atualizar-colunas NotaFinal=nota_parcial_10`.
- **Detalhes algoritmicos:** consulte [`../../modulo-reconciliacao/ARQUITETURA_E_ALGORITMOS.md`](../../modulo-reconciliacao/ARQUITETURA_E_ALGORITMOS.md).
