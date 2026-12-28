# Arquitetura Geral — `support-utils`

Este documento descreve a arquitetura de alto nivel do repositorio usando a notacao **C4** e **Ports & Adapters**, destacando como os modulos se relacionam e como bibliotecas externas permanecem substituiveis.

---

## 1. Contexto do Sistema (C4 — Nivel 1)

```mermaid
flowchart LR
    U["Equipe de Suporte\n(Nao-Tecnicos)"] -->|"Duplo clique\nexecutar_suporte.bat/.sh"| SU["support-utils\n(Hub Grafico + Motores)"]
    DEV["Desenvolvedores\n(Mantenedores)"] -->|"CLI support-utils / pytest / PRs"| SU
    SU -->|"Le e grava localmente"| FILES["Planilhas CSV/XLSX\ne PDFs do SIGAA/Metabase"]
    SU -. "Sem envio externo de dados\n(processamento 100% local)" .-> EXT["Nenhum servidor de dados"]
```

## 2. Conteineres e Camadas (C4 — Nivel 2)

```mermaid
flowchart TD
    subgraph UI["Camada de Apresentacao (MVP)"]
        BOOT["hub/bootstrap_splash.py\n(tkinter stdlib)"]
        HUB["hub/views/\n(customtkinter + BaseModuleView)"]
        PRES["hub/presenters/\n(headless, testaveis)"]
    end

    subgraph WF["Camada de Dominio Especifico"]
        GDS["workflows/disciplina_gds/\nEscala 0-100, Mencoes UnB, Decimal"]
    end

    subgraph MOD["Camada de Modulos Genericos"]
        PDF["pdf_converter/"]
        UNI["unifier/"]
        REC["reconciler/"]
    end

    subgraph CORE["Camada Compartilhada"]
        SC["core/\nio | text | config | bootstrap | os_utils"]
    end

    BOOT --> HUB --> PRES
    PRES --> GDS & PDF & UNI & REC
    GDS -. "Presets opcionais" .-> PDF & UNI & REC
    GDS & PDF & UNI & REC --> SC
```

## 3. Pontos de Extensao (Substituibilidade de Bibliotecas)

| Responsabilidade | Interface (`Protocol`) | Registro / Fabrica | Padrao Atual | Substitutos Futuros Sem Reescrever Dominio |
| --- | --- | --- | --- | --- |
| Leitura tabular | `support_utils.core.io.TabularReader` | `TabularReaderFactory` | `CsvTabularReader`, `ExcelTabularReader` (`openpyxl`) | `python-calamine`, `polars`, `.parquet` |
| Escrita tabular | `support_utils.core.io.TabularWriter` | `TabularWriterFactory` | `StyledExcelWriter`, `CsvTabularWriter` (BOM), `JsonWriter` | `xlsxwriter`, `parquet` |
| Extracao de PDF | `support_utils.pdf_converter.PdfTableExtractor` | `ExtractorRegistry` | `PdfPlumberExtractor` | `pymupdf` (`fitz`), `camelot`, `docling`, OCR |
| Validacao de colunas | `support_utils.unifier.FieldValidator` | `ValidatorRegistry` | `RegexFullMatchValidator`, presets, `AllowedValuesValidator` | `pandera`, `pydantic` |
| Alinhamento de colunas (UNION) | `support_utils.unifier.ColumnAligner` | Injetavel em `suggest_positional_union` / `UnionPresenter` | `HybridSchemaAligner` (lexico + perfil + Hungaro 1-para-1) | Aliases JSON externos, embeddings |
| Execucao assincrona no Hub | `TaskRunner` + workers de modulo | `BaseModuleView.run_background_task` | `multiprocessing` (`spawn`) + `Queue` + polling sob demanda | Qt signals (`PySide6`), fila web |
| Deduplicacao | `support_utils.unifier.DeduplicationStrategy` | Injetavel no engine | `NoDeduplication`, `KeyDeduplication` | Fuzzy dedup |
| Similaridade textual | `support_utils.reconciler.StringSimilarityBackend` | `get/set_default_similarity_backend` | `RapidFuzzBackend` | `jellyfish`, stdlib, embeddings |
| Regras de matching | `support_utils.reconciler.MatchRule` | `RuleRegistry` | Regras `R0`–`R9` | Regras customizadas (`R10+`) |
| Blocking | `support_utils.reconciler.CandidateBlocker` | Injetavel no engine | `MultiKeyBlocker`, `FullScanBlocker` | LSH, trigramas |
| Politica de notas | `support_utils.workflows.disciplina_gds.GradingPolicy` / `RoundingPolicy` | Injetavel na facade | `UnbGradingPolicy`, `BoundaryRoundingPolicy` | Outras instituicoes/escalas |

## 4. Invariantes de Seguranca e Confiabilidade

1. **Preservacao de identificadores:** toda leitura tabular usa `dtype=str` e toda escrita Excel marca colunas de ID/CPF/matricula como formato texto (`@`).
2. **Aritmetica exata em notas:** `src/support_utils/workflows/disciplina_gds` utiliza `decimal.Decimal`, evitando imprecisoes binarias IEEE-754.
3. **Imutabilidade dos arquivos originais:** nenhum modulo sobrescreve arquivos de entrada.
4. **Zero PII no Git:** verificado automaticamente por `scripts/check_pii.py` no CI.
5. **Dependencias sincronizadas:** `pyproject.toml` → `uv.lock` → `requirements.txt` (verificado por `uv lock --check` e `scripts/sync_deps.py --check`).
