# Como Evoluir e Substituir Bibliotecas

Este guia apresenta receitas curtas e praticas para estender o `support-utils` mantendo **Open/Closed Principle (OCP)** e **Inversao de Dependencia (DIP)**.

---

## 1. Substituir `pdfplumber` por outro extrator PDF (ex.: `PyMuPDF` ou `Docling`)

1. Instale a nova biblioteca opcional (ex.: `uv add pymupdf` seguido de `python scripts/sync_deps.py`).
2. Crie uma classe implementando `support_utils.pdf_converter.PdfTableExtractor`:

```python
from collections.abc import Iterator
from pathlib import Path

from support_utils.pdf_converter import ConversionOptions, ExtractedTable


class PyMuPdfExtractor:
    name = "pymupdf"

    def get_page_count(self, pdf_path: Path) -> int:
        import fitz

        with fitz.open(pdf_path) as doc:
            return len(doc)

    def extract_tables(self, pdf_path: Path, options: ConversionOptions) -> Iterator[ExtractedTable]:
        import fitz

        with fitz.open(pdf_path) as doc:
            for idx, page in enumerate(doc, start=1):
                for table in page.find_tables().tables:
                    rows = tuple(tuple(cell for cell in row) for row in table.extract())
                    yield ExtractedTable(page_number=idx, rows=rows)
```

3. Registre sem alterar `engine.py`:

```python
from support_utils.pdf_converter import PdfConversionEngine, create_default_extractor_registry

registry = create_default_extractor_registry().register(PyMuPdfExtractor())
engine = PdfConversionEngine(registry=registry)
```

## 2. Trocar o motor de similaridade textual (`RapidFuzz`)

Implemente `support_utils.reconciler.StringSimilarityBackend` (`ratio`, `token_sort_ratio`, `damerau_levenshtein_distance`) e injete via `set_default_similarity_backend(meu_backend)` ou diretamente no construtor de `ControlledFuzzyNameRule(backend=meu_backend)`.

## 3. Adicionar um novo preset de validacao no `unifier/`

```python
from support_utils.unifier import create_default_validator_registry


class CustomValidator:
    def validate(self, series):
        return series.str.startswith("UnB-")


registry = create_default_validator_registry().register_preset(
    "codigo_unb",
    "Codigo UnB (comeca com UnB-)",
    "O codigo deve comecar com 'UnB-'.",
    CustomValidator(),
)
```

## 4. Plugar um alinhador customizado ou aliases externos no `unifier/`

Implemente `support_utils.unifier.ColumnAligner` (`align(headers_by_file, samples_by_file=None) -> PositionalUnionPlan`) ou forneca equivalencias organizacionais opacas via arquivo JSON sem alterar codigo Python:

```python
from pathlib import Path

from support_utils.unifier import HybridSchemaAligner, load_aliases_from_json, suggest_positional_union

aliases = load_aliases_from_json(Path("configs/unifier/aliases.json"))
aligner = HybridSchemaAligner(alias_map=aliases, threshold=0.62)
plan = suggest_positional_union(headers_by_file, samples_by_file=samples_by_file, aligner=aligner)
```

## 5. Adicionar uma nova tela ao Hub Grafico (`src/support_utils/hub/`)

1. Crie a logica testavel sem display em `src/support_utils/hub/presenters/<nova>_presenter.py`.
2. Crie a tela visual minimalista em `src/support_utils/hub/views/<nova>_view.py` herdando de `BaseModuleView` e reutilizando `ErrorCard`, `ProgressPanel`, `HelpDialog` e `PreviewTable`.
3. Registre a rota em `SupportHubApp.NAV_ITEMS` e `self._view_factories` (carregamento *lazy*) em `src/support_utils/hub/app.py`.
4. Adicione testes headless em `tests/test_hub_presenters.py` e documentacao em `docs/modulos/`.
