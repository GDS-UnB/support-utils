"""Pacote modular para extracao de tabelas em PDF com extratores plugaveis (Ports & Adapters)."""

from .cleaners import (
    ColumnCountNormalizer,
    RepeatedHeaderDeduplicator,
    RowCleaner,
    TableCleanerPipeline,
    WhitespaceAndNewlineCleaner,
)
from .engine import PdfConversionEngine, ProgressCallback
from .exporters import export_conversion_result
from .extractors import (
    ExtractorRegistry,
    PdfPlumberExtractor,
    PdfTableExtractor,
    create_default_extractor_registry,
)
from .models import (
    BatchConversionResult,
    ConversionOptions,
    ExtractedTable,
    ExtractionStrategy,
    FileConversionResult,
    OutputFormat,
)

__all__ = [
    "BatchConversionResult",
    "ColumnCountNormalizer",
    "ConversionOptions",
    "ExtractedTable",
    "ExtractionStrategy",
    "ExtractorRegistry",
    "FileConversionResult",
    "OutputFormat",
    "PdfConversionEngine",
    "PdfPlumberExtractor",
    "PdfTableExtractor",
    "ProgressCallback",
    "RepeatedHeaderDeduplicator",
    "RowCleaner",
    "TableCleanerPipeline",
    "WhitespaceAndNewlineCleaner",
    "create_default_extractor_registry",
    "export_conversion_result",
]
