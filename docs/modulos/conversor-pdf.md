# Referencia Tecnica — `src/support_utils/pdf_converter/`

- **Objetivo:** extrair tabelas de PDFs (arquivo unico ou pasta em lote) para CSV (`utf-8-sig`) e/ou Excel estilizado (`Resumo` + `Dados_Extraidos`).
- **Estrutura:** `models.py`, `extractors.py`, `cleaners.py`, `exporters.py`, `engine.py`, `facade.py`.
- **Passagem unica e progresso granular:** `PdfPlumberExtractor.iter_tables_single_pass` abre cada PDF uma unica vez, reportando progresso antes de cada pagina (inclusive paginas sem tabela), antes da exportacao e respeitando `cancel_event`. No modo pasta (`convert_path`), emite subprogresso composto por arquivo e pagina (`PDF i/N`).
- **Execucao isolada no Hub:** acionado via `run_pdf_conversion_worker` em processo filho (`spawn`) conforme a [ADR-006](../adr/ADR-006-isolamento-processos-fila-hub.md). Na GUI (`PdfView`), o usuário pode selecionar o modo de leitura (`Automático`, `Tabela com linhas/bordas` ou `Tabela sem bordas`) e recebe avisos amarelos em falhas parciais ou PDFs com 0 linhas extraídas.
- **CLI unificada:** `python -m support_utils pdf --input <pdf|pasta> --formato [csv|xlsx|ambos] --estrategia [default|lattice|stream]`.
- **Configs e presets:** `configs/pdf_converter/`.
- **Substituicao de biblioteca:** implemente `PdfTableExtractor` e registre em `ExtractorRegistry`. Veja [`../EVOLUCAO.md`](../EVOLUCAO.md).
