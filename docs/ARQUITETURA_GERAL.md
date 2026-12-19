# Arquitetura Geral — `support-utils`

Este documento descreve a arquitetura de alto nivel do repositorio usando a notacao **C4** e **Ports & Adapters**, destacando como os modulos se relacionam e como bibliotecas externas permanecem substituiveis.

---

## 1. Contexto do Sistema (C4 — Nivel 1)

```mermaid
flowchart LR
    U["Equipe de Suporte\n(Nao-Tecnicos)"] -->|"Duplo clique\nexecutar_suporte.bat/.sh"| SU["support-utils\n(Hub Grafico + Motores)"]
    DEV["Desenvolvedores\n(Mantenedores)"] -->|"CLI / pytest / PRs"| SU
    SU -->|"Le e grava localmente"| FILES["Planilhas CSV/XLSX\ne PDFs do SIGAA/Metabase"]
    SU -. "Sem envio externo de dados\n(processamento 100% local)" .-> EXT["Nenhum servidor de dados"]
```

## 2. Conteineres e Camadas (C4 — Nivel 2)

```mermaid
flowchart TD
    subgraph UI["Camada de Apresentacao (MVP)"]
        BOOT["bootstrap_splash.py\n(tkinter stdlib)"]
        HUB["support_hub/views/\n(customtkinter)"]
        PRES["support_hub/presenters/\n(headless, testaveis)"]
    end

    subgraph WF["Camada de Dominio Especifico"]
        GDS["workflows/disciplina_gds/\nEscala 0-100, Mencoes UnB, Decimal"]
    end

    subgraph MOD["Camada de Modulos Genericos"]
        PDF["conversor-pdfToCsv/conversor/"]
        UNI["unificarBDs/unificador/"]
        REC["modulo-reconciliacao/reconciliador/"]
    end

    subgraph CORE["Camada Compartilhada"]
        SC["support_core/\nio | text | config | bootstrap | os_utils"]
    end

    BOOT --> HUB --> PRES
    PRES --> GDS & PDF & UNI & REC
    GDS -. "Presets opcionais" .-> PDF & UNI & REC
    GDS & PDF & UNI & REC --> SC
```

## 3. Pontos de Extensao (Substituibilidade de Bibliotecas)

| Responsabilidade | Interface (`Protocol`) | Registro / Fabrica | Padrao Atual | Substitutos Futuros Sem Reescrever Dominio |
| --- | --- | --- | --- | --- |
| Leitura tabular | `support_core.io.TabularReader` | `TabularReaderFactory` | `CsvTabularReader`, `ExcelTabularReader` (`openpyxl`) | `python-calamine`, `polars`, `.parquet` |
| Escrita tabular | `support_core.io.TabularWriter` | `TabularWriterFactory` | `StyledExcelWriter`, `CsvTabularWriter` (BOM), `JsonWriter` | `xlsxwriter`, `parquet` |
| Extracao de PDF | `conversor.PdfTableExtractor` | `ExtractorRegistry` | `PdfPlumberExtractor` | `pymupdf` (`fitz`), `camelot`, `docling`, OCR |
| Validacao de colunas | `unificador.FieldValidator` | `ValidatorRegistry` | `RegexFullMatchValidator`, presets, `AllowedValuesValidator` | `pandera`, `pydantic` |
| Deduplicacao | `unificador.DeduplicationStrategy` | Injetavel no engine | `NoDeduplication`, `KeyDeduplication` | Fuzzy dedup |
| Similaridade textual | `reconciliador.StringSimilarityBackend` | `get/set_default_similarity_backend` | `RapidFuzzBackend` | `jellyfish`, stdlib, embeddings |
| Regras de matching | `reconciliador.MatchRule` | `RuleRegistry` | Regras `R0`–`R9` | Regras customizadas (`R10+`) |
| Blocking | `reconciliador.CandidateBlocker` | Injetavel no engine | `MultiKeyBlocker`, `FullScanBlocker` | LSH, trigramas |
| Politica de notas | `workflows.disciplina_gds.GradingPolicy` / `RoundingPolicy` | Injetavel na facade | `UnbGradingPolicy`, `BoundaryRoundingPolicy` | Outras instituicoes/escalas |

## 4. Invariantes de Seguranca e Confiabilidade

1. **Preservacao de identificadores:** toda leitura tabular usa `dtype=str` e toda escrita Excel marca colunas de ID/CPF/matricula como formato texto (`@`).
2. **Aritmetica exata em notas:** `workflows/disciplina_gds` utiliza `decimal.Decimal`, evitando imprecisoes binarias IEEE-754.
3. **Imutabilidade dos arquivos originais:** nenhum modulo sobrescreve arquivos de entrada.
4. **Zero PII no Git:** verificado automaticamente por `scripts/check_pii.py` no CI.
