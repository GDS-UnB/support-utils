# ADR-001: Remocao Definitiva de `sinc-datasets-fuzzy/`

- **Status:** Aceita
- **Data:** 2026-12-19

## Contexto
O repositorio possuia dois modulos com forte sobreposicao: `sinc-datasets-fuzzy/` (busca $O(N \times M)$ com `fuzz.WRatio`) e `modulo-reconciliacao/` (blocking por bigramas, Damerau-Levenshtein, anti-colisao e regras `R0`–`R9`). Alem disso, `sinc-datasets-fuzzy/` continha bugs criticos: falso positivo na validacao previa (`already_synced`), descarte silencioso de linhas sem chave e colapso de homonimos com `drop_duplicates(keep='first')`.

## Decisao
Remover definitivamente o diretorio `sinc-datasets-fuzzy/` **sem camada de retrocompatibilidade** e consolidar todos os fluxos de cruzamento e atualizacao de colunas no `modulo-reconciliacao/` (incluindo o novo `ReviewDecisionApplier`).

## Consequencias
- **Positivas:** elimina duplicacao (DRY), reduz bugs silenciosos e simplifica a escolha para usuarios nao tecnicos.
- **Negativas:** scripts antigos que invocavam `sincronizador_bases.py` diretamente devem migrar para `reconciliar.py` ou para o Hub Grafico.
