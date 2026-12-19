"""Testes unitarios do pacote conversor (extratores, cleaners, lote, caminhos e exit codes)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import openpyxl
import pytest
from conversor import (
    ConversionOptions,
    ExtractedTable,
    ExtractorRegistry,
    PdfConversionEngine,
)
from converter_pdf import main as cli_main
from pdfToCsv import converter_pdf_para_csv_unificado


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
    out_path, total = converter_pdf_para_csv_unificado(missing)
    assert out_path is None
    assert total == 0


def test_unregistered_extractor_raises_value_error(tmp_path: Path) -> None:
    pdf = tmp_path / "x.pdf"
    pdf.write_bytes(b"%PDF")
    with pytest.raises(ValueError, match="nao registrado"):
        PdfConversionEngine().convert_file(pdf, options=ConversionOptions(extractor_name="inexistente"))
