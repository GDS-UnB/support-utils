"""Testes unitarios do pacote conversor (extratores, cleaners, lote, caminhos e exit codes)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import openpyxl
import pytest

from support_utils.pdf_converter import (
    ConversionOptions,
    ExtractedTable,
    ExtractorRegistry,
    PdfConversionEngine,
)
from support_utils.pdf_converter.facade import main as cli_main


class _FakeExtractor:
    name = "fake"

    def __init__(self, tables: list[ExtractedTable], total_pages: int) -> None:
        self._tables = tables
        self._total_pages = total_pages

    def get_page_count(self, pdf_path: Path) -> int:
        return self._total_pages

    def extract_tables(self, pdf_path: Path, options: ConversionOptions) -> Iterator[ExtractedTable]:
        yield from self._tables


class _FailingExtractor:
    name = "failing"

    def __init__(self, exc: Exception) -> None:
        self._exc = exc

    def get_page_count(self, pdf_path: Path) -> int:
        raise self._exc

    def extract_tables(self, pdf_path: Path, options: ConversionOptions) -> Iterator[ExtractedTable]:
        return iter(())


def test_cleaners_dedup_newlines_and_column_normalization(tmp_path: Path) -> None:
    nested = tmp_path / "dados" / "2026.2"
    nested.mkdir(parents=True)
    pdf_file = nested / "lista.v2.PDF"
    pdf_file.write_bytes(b"%PDF-1.4 dummy")

    tables = [
        ExtractedTable(
            page_number=1,
            rows=(
                ("MATRÍCULA", "NOME\nCOMPLETO", "ASSINATURA"),
                ("001234567", "Maria\nExemplo", None),
                ("002345678", "João   Teste"),  # falta 1 coluna
            ),
        ),
        ExtractedTable(
            page_number=2,
            rows=(
                ("MATRÍCULA", "NOME COMPLETO", "ASSINATURA"),  # cabecalho repetido
                ("003456789", "Ana Modelo", "OK", "extra"),  # 1 coluna extra
            ),
        ),
    ]
    registry = ExtractorRegistry().register(_FakeExtractor(tables, total_pages=3))
    engine = PdfConversionEngine(registry=registry)

    res = engine.convert_file(
        pdf_file,
        options=ConversionOptions(extractor_name="fake", output_format="ambos"),
    )
    assert res.success is True
    assert res.total_pages == 3
    assert res.total_rows == 3
    assert res.pages_without_tables == (3,)
    assert res.headers == ("MATRÍCULA", "NOME COMPLETO", "ASSINATURA")
    assert len(res.output_files) == 2

    csv_path = next(p for p in res.output_files if p.suffix == ".csv")
    assert csv_path.parent == nested / "output_lista.v2"
    raw = csv_path.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig")
    assert "Maria Exemplo" in text
    assert "João Teste," in text
    assert "extra" not in text

    xlsx_path = next(p for p in res.output_files if p.suffix == ".xlsx")
    wb = openpyxl.load_workbook(xlsx_path)
    assert wb.sheetnames == ["Resumo", "Dados_Extraidos"]
    assert wb["Dados_Extraidos"].max_row == 4


def test_batch_conversion_and_password_error(tmp_path: Path) -> None:
    pdf_a = tmp_path / "a.pdf"
    pdf_b = tmp_path / "b.pdf"
    pdf_a.write_bytes(b"%PDF")
    pdf_b.write_bytes(b"%PDF")

    tables = [ExtractedTable(page_number=1, rows=(("ID", "NOME"), ("1", "Teste")))]
    registry = ExtractorRegistry().register(_FakeExtractor(tables, total_pages=1))
    engine = PdfConversionEngine(registry=registry)

    batch = engine.convert_path(tmp_path, options=ConversionOptions(extractor_name="fake"))
    assert batch.succeeded == 2
    assert batch.failed == 0
    assert batch.total_rows == 2

    fail_reg = ExtractorRegistry().register(_FailingExtractor(RuntimeError("PDF requires password")))
    fail_res = PdfConversionEngine(registry=fail_reg).convert_file(
        pdf_a, options=ConversionOptions(extractor_name="failing")
    )
    assert fail_res.success is False
    assert fail_res.error is not None
    assert "senha" in fail_res.error.lower()


def test_missing_file_returns_nonzero_exit_code(tmp_path: Path) -> None:
    missing = tmp_path / "nao_existe.pdf"
    assert cli_main(["--input", str(missing)]) == 1


def test_unregistered_extractor_raises_value_error(tmp_path: Path) -> None:
    pdf = tmp_path / "x.pdf"
    pdf.write_bytes(b"%PDF")
    with pytest.raises(ValueError, match="nao registrado"):
        PdfConversionEngine().convert_file(pdf, options=ConversionOptions(extractor_name="inexistente"))


def test_pdfplumber_extractor_with_mock(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import types

    from support_utils.pdf_converter.extractors import PdfPlumberExtractor, _build_pdfplumber_settings

    assert _build_pdfplumber_settings("lattice") == {
        "vertical_strategy": "lines",
        "horizontal_strategy": "lines",
    }
    assert _build_pdfplumber_settings("stream") == {
        "vertical_strategy": "text",
        "horizontal_strategy": "text",
    }
    assert _build_pdfplumber_settings("default") is None

    class _FakePage:
        def extract_tables(self, table_settings=None):
            return [[["MAT", "NOME"], ["1", "Ana"]], []]

    class _FakePdf:
        pages = [_FakePage()]

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

    fake_mod = types.SimpleNamespace(open=lambda _p: _FakePdf())
    monkeypatch.setitem(__import__("sys").modules, "pdfplumber", fake_mod)

    ext = PdfPlumberExtractor()
    pdf = tmp_path / "mock.pdf"
    pdf.write_bytes(b"%PDF")
    assert ext.get_page_count(pdf) == 1
    tables = list(ext.extract_tables(pdf, ConversionOptions(strategy="lattice")))
    assert len(tables) == 1
    assert tables[0].page_number == 1


def test_pdfplumber_single_pass_progress_empty_pages_and_cancel(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import threading
    import types

    from support_utils.pdf_converter.extractors import PdfPlumberExtractor

    open_calls = 0

    class _FakePage:
        def __init__(self, rows):
            self._rows = rows

        def extract_tables(self, table_settings=None):
            return self._rows

    class _FakePdf:
        def __init__(self, pages):
            self.pages = pages

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

    pages_seq = [
        _FakePage([]),  # pagina sem tabela
        _FakePage([[["MAT", "NOME"], ["1", "Ana"]]]),
        _FakePage([[["2", "Bruno"]]]),
    ]

    def _fake_open(_p):
        nonlocal open_calls
        open_calls += 1
        return _FakePdf(pages_seq)

    monkeypatch.setitem(__import__("sys").modules, "pdfplumber", types.SimpleNamespace(open=_fake_open))

    pdf = tmp_path / "single_pass.pdf"
    pdf.write_bytes(b"%PDF")
    progress_events: list[tuple[int, int, str]] = []
    reg = ExtractorRegistry().register(PdfPlumberExtractor())
    engine = PdfConversionEngine(registry=reg)

    res = engine.convert_file(
        pdf,
        options=ConversionOptions(output_format="csv"),
        on_progress=lambda s, t, m: progress_events.append((s, t, m)),
    )
    assert res.success is True
    assert open_calls == 1
    assert res.total_pages == 3
    assert res.pages_without_tables == (1,)
    assert any("pagina 1 de 3" in msg for _, _, msg in progress_events)
    assert any("Salvando planilhas" in msg for _, _, msg in progress_events)

    # Cancelamento durante a leitura
    cancel_ev = threading.Event()
    cancel_ev.set()
    res_cancel = engine.convert_file(
        pdf,
        options=ConversionOptions(output_format="csv"),
        cancel_event=cancel_ev,
    )
    assert res_cancel.success is False
    assert "cancelada" in (res_cancel.error or "").lower()

    # PDF com 0 paginas
    pages_seq.clear()
    open_calls = 0
    empty_res = list(PdfPlumberExtractor().iter_tables_single_pass(pdf, ConversionOptions()))
    assert empty_res == [(0, None)]
    assert open_calls == 1


def test_batch_conversion_reports_composite_subprogress(tmp_path: Path) -> None:
    pdf_a = tmp_path / "a.pdf"
    pdf_b = tmp_path / "b.pdf"
    pdf_a.write_bytes(b"%PDF")
    pdf_b.write_bytes(b"%PDF")

    tables = [ExtractedTable(page_number=1, rows=(("ID", "NOME"), ("1", "Teste")))]
    reg = ExtractorRegistry().register(_FakeExtractor(tables, total_pages=1))
    events: list[tuple[int, int, str]] = []

    batch = PdfConversionEngine(registry=reg).convert_path(
        tmp_path,
        options=ConversionOptions(extractor_name="fake", output_format="csv"),
        on_progress=lambda s, t, m: events.append((s, t, m)),
    )
    assert batch.succeeded == 2
    assert any("PDF 1/2 (a.pdf)" in m for _, _, m in events)
    assert any("PDF 2/2 (b.pdf)" in m for _, _, m in events)
    assert any(t == 200 for _, t, _ in events)

