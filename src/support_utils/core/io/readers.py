"""Leitores tabulares preservando campos como texto (Strategy + Factory OCP)."""

from __future__ import annotations

import csv
import importlib.util
from pathlib import Path
from typing import Any, Protocol

import pandas as pd


class TabularReader(Protocol):
    """Contrato Strategy para leitura tabular mantendo identificadores como texto."""

    def read(self, file_path: Path, **options: Any) -> pd.DataFrame: ...


def _detect_csv_delimiter(sample: str) -> str:
    """Identifica delimitador mais provavel (',', ';' ou tab) em uma amostra CSV."""
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
        return dialect.delimiter
    except csv.Error:
        first_line = sample.splitlines()[0] if sample else ""
        counts = {
            ";": first_line.count(";"),
            "\t": first_line.count("\t"),
            ",": first_line.count(","),
        }
        best = max(counts, key=lambda sep: counts[sep])
        return best if counts[best] > 0 else ","


class CsvTabularReader:
    """Leitor CSV com deteccao automatica de encoding (utf-8-sig -> cp1252 -> latin-1) e delimitador."""

    DEFAULT_ENCODINGS: tuple[str, ...] = ("utf-8-sig", "cp1252", "latin-1")

    def read(self, file_path: Path, **options: Any) -> pd.DataFrame:
        forced_sep: str | None = options.get("sep")
        forced_enc: str | None = options.get("encoding")
        encodings = (forced_enc,) if forced_enc else self.DEFAULT_ENCODINGS

        last_err: Exception | None = None
        for enc in encodings:
            try:
                with open(file_path, encoding=enc, errors="strict") as f:
                    sample = f.read(8192)
                sep = forced_sep or _detect_csv_delimiter(sample)
                return pd.read_csv(file_path, encoding=enc, sep=sep, dtype=str).fillna("")
            except UnicodeDecodeError as err:
                last_err = err
        raise ValueError(f"Nao foi possivel decodificar o CSV '{file_path.name}': {last_err}")


class ExcelTabularReader:
    """Leitor de planilhas Excel (.xlsx/.xlsm) preservando todas as celulas como texto."""

    def __init__(self, default_engine: str = "openpyxl") -> None:
        self._default_engine = default_engine

    def _resolve_engine(self, requested: str | None) -> str:
        engine = requested or self._default_engine
        if engine == "calamine" and importlib.util.find_spec("python_calamine") is None:
            return "openpyxl"
        return engine

    def read(self, file_path: Path, **options: Any) -> pd.DataFrame:
        sheet_name: str | int = options.get("sheet_name", 0)
        engine = self._resolve_engine(options.get("engine"))
        return pd.read_excel(file_path, sheet_name=sheet_name, engine=engine, dtype=str).fillna("")


class TabularReaderFactory:
    """Fabrica extensivel de leitores tabulares indexada por extensao (OCP)."""

    def __init__(self) -> None:
        self._readers: dict[str, TabularReader] = {}

    def register(self, extension: str, reader: TabularReader) -> None:
        ext = extension.strip().lower()
        if not ext.startswith("."):
            ext = f".{ext}"
        self._readers[ext] = reader

    def supported_extensions(self) -> tuple[str, ...]:
        return tuple(sorted(self._readers.keys()))

    def get_reader(self, file_path: Path) -> TabularReader:
        suffix = file_path.suffix.lower()
        reader = self._readers.get(suffix)
        if reader is None:
            supported = ", ".join(self.supported_extensions())
            raise ValueError(f"Formato nao suportado para '{file_path.name}'. Formatos aceitos: {supported}.")
        return reader

    def read(self, file_path: Path, **options: Any) -> pd.DataFrame:
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"Arquivo nao encontrado: {path}")
        return self.get_reader(path).read(path, **options)

    def read_headers(self, file_path: Path, **options: Any) -> list[str]:
        """Le rapidamente apenas os cabecalhos de uma planilha."""
        df = self.read(file_path, **options)
        return [str(col) for col in df.columns]

    @classmethod
    def create_default(cls) -> TabularReaderFactory:
        factory = cls()
        factory.register(".csv", CsvTabularReader())
        factory.register(".tsv", _TsvTabularReader())
        excel = ExcelTabularReader()
        factory.register(".xlsx", excel)
        factory.register(".xlsm", excel)
        return factory


class _TsvTabularReader(CsvTabularReader):
    """Leitor dedicado para arquivos separados por tabulacao (.tsv)."""

    def read(self, file_path: Path, **options: Any) -> pd.DataFrame:
        opts = dict(options)
        opts.setdefault("sep", "\t")
        return super().read(file_path, **opts)
