"""Wrapper retrocompativel para converter um PDF em CSV unificado.

Recomendacao: para uso grafico, abra 'executar_suporte.bat' na raiz do repositorio.
"""

from __future__ import annotations

import sys
from pathlib import Path

_SCRIPT_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _SCRIPT_DIR.parent
for _p in (_SCRIPT_DIR, _REPO_ROOT):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from conversor import ConversionOptions, PdfConversionEngine  # noqa: E402


def converter_pdf_para_csv_unificado(pdf_path: str | Path) -> tuple[str | None, int]:
    """Converte um PDF para CSV UTF-8 BOM e retorna (caminho_csv, total_linhas_com_cabecalho)."""
    path = Path(pdf_path)
    result = PdfConversionEngine().convert_file(path, options=ConversionOptions(output_format="csv"))
    if not result.success:
        print(f"Erro: {result.error}")
        return None, 0
    csv_file = str(result.output_files[0]) if result.output_files else None
    total_with_header = result.total_rows + (1 if result.headers else 0)
    print(f"Arquivo PDF de {result.total_pages} pagina(s) convertido para: {csv_file}")
    print(f"Total de linhas no CSV unificado: {total_with_header}")
    return csv_file, total_with_header


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Uso: python pdfToCsv.py <caminho_do_arquivo.pdf>")
        sys.exit(1)
    out_path, _ = converter_pdf_para_csv_unificado(sys.argv[1])
    sys.exit(0 if out_path is not None else 1)
