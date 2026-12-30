"""Entrypoint dedicado para builds congelados (PyInstaller --onedir).

Executa `multiprocessing.freeze_support()` antes de qualquer import gráfico e
fornece `--self-check` para validação automatizada do binário final no CI.
"""

from __future__ import annotations

import multiprocessing
import os
import sys
import tempfile
import time
from pathlib import Path


def _ensure_stdio() -> None:
    """Evita AttributeError em print()/logging quando console=False (Windows --windowed)."""
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115


def _build_tiny_table_pdf() -> bytes:
    """Gera um PDF 1.4 mínimo em memória com tabela vetorial para validar pdfplumber/pdfium."""
    cmds = "\n".join(
        [
            "0.5 w",
            "40 740 m 340 740 l S",
            "40 716 m 340 716 l S",
            "40 692 m 340 692 l S",
            "40 740 m 40 692 l S",
            "190 740 m 190 692 l S",
            "340 740 m 340 692 l S",
            "BT /F1 10 Tf 46 724 Td (Matricula) Tj ET",
            "BT /F1 10 Tf 196 724 Td (Nome) Tj ET",
            "BT /F1 10 Tf 46 700 Td (001234567) Tj ET",
            "BT /F1 10 Tf 196 700 Td (Ana Exemplo) Tj ET",
        ]
    ).encode("cp1252")
    objs = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        (
            b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >> endobj\n"
        ),
        b"4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >> endobj\n",
        f"5 0 obj << /Length {len(cmds)} >> stream\n".encode() + cmds + b"\nendstream endobj\n",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objs:
        offsets.append(len(out))
        out.extend(obj)
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode())
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode())
    out.extend(f"trailer << /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode())
    return bytes(out)


def _run_self_check() -> int:
    """Valida recursos empacotados, DLLs nativas, presets configs/ e multiprocessing spawn."""
    import customtkinter
    import openpyxl
    import pandas
    import pdfminer.high_level
    import pdfplumber
    import pypdfium2
    import pypdfium2_raw
    import rapidfuzz

    import support_utils
    from support_utils.core.os_utils import get_app_root
    from support_utils.hub.presenters import TaskRunner
    from support_utils.hub.presenters.workers import run_pdf_conversion_worker

    _ = (openpyxl, pandas, pdfminer.high_level, pdfplumber, pypdfium2, pypdfium2_raw, rapidfuzz)

    app_root = get_app_root()
    configs_dir = app_root / "configs"
    if not configs_dir.is_dir():
        print(f"ERRO [self-check]: diretorio configs nao encontrado em {app_root}", file=sys.stderr)
        return 1

    ctk_theme = Path(customtkinter.__file__).parent / "assets" / "themes" / "blue.json"
    if not ctk_theme.is_file():
        print(f"ERRO [self-check]: tema do customtkinter ausente em {ctk_theme}", file=sys.stderr)
        return 1

    with tempfile.TemporaryDirectory(prefix="gds_selfcheck_") as tmp:
        tmp_path = Path(tmp)
        pdf_path = tmp_path / "selfcheck.pdf"
        out_dir = tmp_path / "out"
        pdf_path.write_bytes(_build_tiny_table_pdf())

        runner = TaskRunner()
        runner.run_in_process(
            run_pdf_conversion_worker,
            {
                "input_path": str(pdf_path),
                "output_dir": str(out_dir),
                "output_format": "csv",
                "strategy": "default",
                "deduplicate_headers": True,
            },
        )
        events = []
        for _ in range(300):
            events.extend(runner.poll_events())
            if any(ev.kind in ("done", "error", "cancelled") for ev in events):
                break
            time.sleep(0.05)
        runner.cleanup()

        if not any(ev.kind == "done" for ev in events):
            print(f"ERRO [self-check]: worker spawn falhou ({events})", file=sys.stderr)
            return 1

        csv_files = list(out_dir.glob("*.csv"))
        if len(csv_files) != 1 or "001234567" not in csv_files[0].read_text(encoding="utf-8-sig"):
            print("ERRO [self-check]: CSV gerado invalido ou perdeu zero a esquerda.", file=sys.stderr)
            return 1

    print(f"SELF-CHECK OK (support-utils v{support_utils.__version__})")
    return 0


def main(argv: list[str] | None = None) -> int:
    _ensure_stdio()
    args = list(sys.argv[1:] if argv is None else argv)

    if "--self-check" in args:
        return _run_self_check()

    from support_utils.cli import SUBCOMMANDS

    if args and (args[0] in SUBCOMMANDS or args[0] in ("-h", "--help")):
        from support_utils.cli import main as cli_main

        return cli_main(args)

    from support_utils.hub.app import main as hub_main

    return hub_main(args)


if __name__ == "__main__":
    multiprocessing.freeze_support()
    raise SystemExit(main())
