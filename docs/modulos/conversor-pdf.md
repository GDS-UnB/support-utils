# Referencia Tecnica — `conversor-pdfToCsv/`

- **Objetivo:** extrair tabelas de PDFs (arquivo unico ou pasta em lote) para CSV (`utf-8-sig`) e/ou Excel estilizado (`Resumo` + `Dados_Extraidos`).
- **Pacote:** `conversor/` (`models`, `extractors`, `cleaners`, `exporters`, `engine`).
- **CLI secundaria:** `converter_pdf.py --input <pdf|pasta> --formato [csv|xlsx|ambos] --estrategia [default|lattice|stream]`.
- **Wrapper legado:** `pdfToCsv.py` preserva `converter_pdf_para_csv_unificado(pdf_path)` corrigindo o antigo bug de path (`Path.parent / f"output_{Path.stem}"`).
- **Substituicao de biblioteca:** implemente `PdfTableExtractor` e registre em `ExtractorRegistry`. Veja [`../EVOLUCAO.md`](../EVOLUCAO.md).
