"""Motor de unificacao vertical (UNION) e validacao de bases (SRP + DIP)."""

from __future__ import annotations

import threading
from collections.abc import Callable, Sequence
from pathlib import Path

import pandas as pd

from support_utils.core.io import TabularReaderFactory

from .deduplicator import DeduplicationStrategy, KeyDeduplication, NoDeduplication
from .models import (
    FileReadReport,
    UnificationOptions,
    UnificationResult,
)
from .schema import ColumnMapper, apply_positional_union
from .validators import ValidatorRegistry, apply_validations, create_default_validator_registry

ProgressCallback = Callable[[int, int, str], None]


def discover_input_files(
    input_dir: Path, supported_extensions: Sequence[str] = (".csv", ".xlsx", ".xlsm")
) -> list[Path]:
    """Lista arquivos tabulares validos na pasta, ignorando temporarios '~$' do Excel."""
    ext_set = {e.lower() for e in supported_extensions}
    return sorted(
        p
        for p in input_dir.iterdir()
        if p.is_file() and not p.name.startswith("~$") and p.suffix.lower() in ext_set
    )


class UnificationEngine:
    """Orquestra leitura em texto puro, UNION posicional ou por sinonimos, validacao e deduplicacao."""

    def __init__(
        self,
        reader_factory: TabularReaderFactory | None = None,
        validator_registry: ValidatorRegistry | None = None,
    ) -> None:
        self._reader_factory = reader_factory or TabularReaderFactory.create_default()
        self._validator_registry = validator_registry or create_default_validator_registry()

    def _build_deduplicator(self, options: UnificationOptions) -> DeduplicationStrategy:
        if options.deduplication_mode == "nenhuma" or not options.deduplication_keys:
            return NoDeduplication()
        if options.deduplication_mode == "manter_primeiro":
            return KeyDeduplication(options.deduplication_keys, keep="first")
        return KeyDeduplication(options.deduplication_keys, keep="last")

    def unify_files(
        self,
        files: Sequence[Path],
        options: UnificationOptions | None = None,
        on_progress: ProgressCallback | None = None,
        cancel_event: threading.Event | None = None,
    ) -> UnificationResult:
        opts = options or UnificationOptions()
        if not files:
            raise ValueError("Nenhum arquivo .csv ou .xlsx selecionado para unificacao.")

        reports: list[FileReadReport] = []
        raw_tables: dict[str, pd.DataFrame] = {}
        total_files = len(files)

        for idx, file_path in enumerate(files, start=1):
            if cancel_event is not None and cancel_event.is_set():
                raise RuntimeError("Unificacao cancelada pelo usuario.")
            if on_progress is not None:
                on_progress(idx, total_files, f"Lendo arquivo {idx} de {total_files}: {file_path.name}")
            try:
                df = self._reader_factory.read(
                    file_path,
                    sheet_name=opts.sheet_name,
                    engine=opts.excel_engine,
                )
            except Exception as exc:
                err_msg = str(exc) or type(exc).__name__
                reports.append(
                    FileReadReport(
                        filename=file_path.name,
                        rows=0,
                        status="ERRO",
                        error=err_msg,
                    )
                )
                if opts.read_error_policy == "interromper":
                    raise RuntimeError(f"Erro ao ler '{file_path.name}': {err_msg}") from exc
                continue

            if df.empty:
                reports.append(
                    FileReadReport(
                        filename=file_path.name,
                        rows=0,
                        status="VAZIO",
                        columns_found=tuple(str(c) for c in df.columns),
                    )
                )
                continue

            raw_tables[file_path.name] = df
            reports.append(
                FileReadReport(
                    filename=file_path.name,
                    rows=len(df),
                    status="OK",
                    columns_found=tuple(str(c) for c in df.columns),
                )
            )

        if not raw_tables:
            raise ValueError("Nenhum dos arquivos selecionados continha dados validos para unificacao.")

        if opts.positional_plan is not None:
            consolidated = apply_positional_union(
                raw_tables,
                opts.positional_plan,
                include_origin=opts.include_origin,
            )
            final_reports = reports
        else:
            mapper = ColumnMapper(opts.column_mapping)
            mapped_frames: list[pd.DataFrame] = []
            ref_cols: set[str] | None = None
            final_reports = []
            for report in reports:
                if report.status != "OK":
                    final_reports.append(report)
                    continue
                mapped = mapper.map_dataframe(raw_tables[report.filename])
                if opts.include_origin:
                    if "ORIGEM" in mapped.columns:
                        cleaned_origin = mapped["ORIGEM"].replace(r"^\s*$", "", regex=True)
                        mapped["ORIGEM"] = cleaned_origin.where(cleaned_origin != "", report.filename)
                    else:
                        mapped["ORIGEM"] = report.filename
                cur_cols = set(mapped.columns)
                if ref_cols is None:
                    ref_cols = cur_cols
                    missing: tuple[str, ...] = ()
                    extra: tuple[str, ...] = ()
                else:
                    missing = tuple(sorted(ref_cols - cur_cols))
                    extra = tuple(sorted(cur_cols - ref_cols))
                final_reports.append(
                    FileReadReport(
                        filename=report.filename,
                        rows=report.rows,
                        status=report.status,
                        columns_found=report.columns_found,
                        missing_columns=missing,
                        extra_columns=extra,
                    )
                )
                mapped_frames.append(mapped)
            consolidated = pd.concat(mapped_frames, ignore_index=True)

        total_bruto = len(consolidated)
        valid_df, invalid_df, val_warnings = apply_validations(
            consolidated,
            opts.validations,
            registry=self._validator_registry,
        )

        dedup = self._build_deduplicator(opts)
        unique_df, duplicates_df = dedup.apply(valid_df)

        stats = {
            "arquivos_ok": sum(1 for r in final_reports if r.status == "OK"),
            "arquivos_erro": sum(1 for r in final_reports if r.status == "ERRO"),
            "arquivos_vazios": sum(1 for r in final_reports if r.status == "VAZIO"),
            "total_bruto": total_bruto,
            "total_validos": len(unique_df),
            "total_invalidos": len(invalid_df),
            "total_duplicados": len(duplicates_df),
            "avisos": val_warnings,
        }
        return UnificationResult(
            valid_df=unique_df,
            invalid_df=invalid_df,
            duplicates_df=duplicates_df,
            file_reports=tuple(final_reports),
            stats=stats,
        )

    def unify_directory(
        self,
        input_dir: Path,
        options: UnificationOptions | None = None,
        on_progress: ProgressCallback | None = None,
        cancel_event: threading.Event | None = None,
    ) -> UnificationResult:
        if not input_dir.exists() or not input_dir.is_dir():
            raise FileNotFoundError(f"Diretorio de entrada nao encontrado: {input_dir}")
        files = discover_input_files(input_dir, self._reader_factory.supported_extensions())
        return self.unify_files(files, options=options, on_progress=on_progress, cancel_event=cancel_event)
