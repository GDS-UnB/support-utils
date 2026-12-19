"""Leitores e escritores tabulares extensíveis (Strategy + Factory OCP)."""

from .readers import (
    CsvTabularReader,
    ExcelTabularReader,
    TabularReader,
    TabularReaderFactory,
)
from .writers import (
    CsvTabularWriter,
    JsonWriter,
    SheetSpec,
    StyledExcelWriter,
    TabularWriter,
    TabularWriterFactory,
)

__all__ = [
    "CsvTabularReader",
    "CsvTabularWriter",
    "ExcelTabularReader",
    "JsonWriter",
    "SheetSpec",
    "StyledExcelWriter",
    "TabularReader",
    "TabularReaderFactory",
    "TabularWriter",
    "TabularWriterFactory",
]
