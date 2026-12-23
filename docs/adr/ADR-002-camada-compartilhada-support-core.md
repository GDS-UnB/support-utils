# ADR-002: Camada Compartilhada `support_core/`

- **Status:** Aceita
- **Data:** 2026-12-19

## Contexto
Cada modulo reimplementava leitura CSV/XLSX, normalizacao Unicode NFD, limpeza de `.0`, resolucao de caminhos e escrita Excel de maneira inconsistente (ex.: `utf-8` sem BOM no conversor PDF, falta de `dtype=str` no unificador, falta de `cp1252`).

## Decisao
Extrair a infraestrutura transversal para o pacote `support_core/` (`io`, `text`, `config`, `bootstrap`, `os_utils`), expondo contratos `Protocol` e fabricas (`TabularReaderFactory`, `TabularWriterFactory`).

## Consequencias
- **Positivas:** consistencia de encoding/tipos em todo o repositorio, manutencao em ponto unico e testes centralizados.
- **Negativas:** exige que scripts executados isoladamente incluam a raiz do repositorio no `sys.path` (ou instalacao editavel `pip install -e .`).

> **Nota histórica:** os caminhos originais foram unificados sob `src/support_utils/core/` (eliminando os `sys.path.insert`) conforme a [ADR-005](ADR-005-layout-src-pacote-unico.md).
