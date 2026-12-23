# Referencia Tecnica — `src/support_utils/pdf_converter/`

- **Objetivo:** extrair tabelas de PDFs (arquivo unico ou pasta em lote) para CSV (`utf-8-sig`) e/ou Excel estilizado (`Resumo` + `Dados_Extraidos`).
- **Estrutura:** `models.py`, `extractors.py`, `cleaners.py`, `exporters.py`, `engine.py`, `facade.py`.
- **CLI unificada:** `python -m support_utils pdf --input <pdf|pasta> --formato [csv|xlsx|ambos] --estrategia [default|lattice|stream]`.
- **Configs e presets:** `configs/pdf_converter/`.
- **Substituicao de biblioteca:** implemente `PdfTableExtractor` e registre em `ExtractorRegistry`. Veja [`../EVOLUCAO.md`](../EVOLUCAO.md).
