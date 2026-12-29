"""Geradores 100% sinteticos (LGPD-safe) de PDFs binarios e massas de teste multi-modulo."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import pandas as pd


def build_minimal_table_pdf(rows: Sequence[Sequence[str]]) -> bytes:
    """Gera PDF 1.4 valido em memoria com grade vetorial e texto WinAnsiEncoding (cp1252)."""
    if not rows:
        raise ValueError("Informe ao menos uma linha para gerar o PDF sintetico.")
    col_w, row_h = 170, 24
    x0, y0 = 40, 740
    n_rows = len(rows)
    n_cols = len(rows[0])

    cmds = ["0.5 w"]
    for r in range(n_rows + 1):
        y = y0 - r * row_h
        cmds.append(f"{x0} {y} m {x0 + n_cols * col_w} {y} l S")
    for c in range(n_cols + 1):
        x = x0 + c * col_w
        cmds.append(f"{x} {y0} m {x} {y0 - n_rows * row_h} l S")

    for r, row in enumerate(rows):
        y = y0 - r * row_h - 16
        for c, val in enumerate(row):
            x = x0 + c * col_w + 6
            safe = str(val).replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            cmds.append(f"BT /F1 10 Tf {x} {y} Td ({safe}) Tj ET")

    stream = "\n".join(cmds).encode("cp1252")
    objs = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        (
            b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >> endobj\n"
        ),
        b"4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >> endobj\n",
        f"5 0 obj << /Length {len(stream)} >> stream\n".encode() + stream + b"\nendstream endobj\n",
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


def create_semester_dataset(base_dir: Path) -> dict[str, Path]:
    """Cria em base_dir uma massa sintetica completa cobrindo todos os modulos do repositorio."""
    base_dir.mkdir(parents=True, exist_ok=True)
    lote_a = base_dir / "lote_a"
    lote_b = base_dir / "lote_b"
    lote_c = base_dir / "lote_c"
    for folder in (lote_a, lote_b, lote_c):
        folder.mkdir(parents=True, exist_ok=True)

    # 1. PDF binario real (WinAnsi/cp1252) com zero a esquerda e acentuacao PT-BR
    pdf_path = base_dir / "oficina_01.pdf"
    pdf_bytes = build_minimal_table_pdf(
        [
            ["Matrícula", "Nome Completo", "Evento"],
            ["001234567", "Ana Exemplo", "Oficina 1"],
            ["200000001", "Bruno Sintetico", "Oficina 1"],
            ["200000002", "Carla Teste", "Oficina 1"],
        ]
    )
    pdf_path.write_bytes(pdf_bytes)

    # 2. Planilhas heterogeneas para o UNION (inclui homonimos, cp1252 ';', abreviacao e duplicata)
    lote_a_csv = lote_a / "lista.csv"
    lote_a_csv.write_text(
        "Matrícula,Nome Completo,Evento\n200000003,Davi Modelo,Oficina 2\n200000004,Eva Ficticia,Oficina 2\n",
        encoding="utf-8-sig",
    )

    lote_b_csv = lote_b / "lista.csv"
    lote_b_csv.write_text(
        "Mat.;nome;Evento\n001234567;Ana Exemplo;Oficina 1\n200000005;Felipe Demonstracao;Oficina 3\n",
        encoding="cp1252",
    )

    lote_c_xlsx = lote_c / "lista.xlsx"
    pd.DataFrame(
        [
            {
                "MATRICULA": "200000006",
                "NOME": "Gabriela Amostra",
                "Evento": "Oficina 4",
                "Observacao": "Monitora",
            }
        ]
    ).to_excel(lote_c_xlsx, index=False)

    # 3. Tabela base de notas (escala 0-100) + candidata + lista oficial anti-colisao
    base_notas = base_dir / "base_notas.csv"
    pd.DataFrame(
        [
            {
                "matricula": "001234567",
                "nome": "Ana Exemplo",
                "email": "ana@exemplo.local",
                "Frequencia (%)": "90",
                "NotaFinal": "0",
                "Mencao": "SR",
            },
            {
                "matricula": "200000001",
                "nome": "Bruno Sintetico",
                "email": "bruno@exemplo.local",
                "Frequencia (%)": "85",
                "NotaFinal": "0",
                "Mencao": "SR",
            },
            {
                "matricula": "200000002",
                "nome": "Carla Teste",
                "email": "carla@exemplo.local",
                "Frequencia (%)": "80",
                "NotaFinal": "49",
                "Mencao": "MI",
            },
            {
                "matricula": "200000003",
                "nome": "Davi Modelo",
                "email": "davi@exemplo.local",
                "Frequencia (%)": "65",
                "NotaFinal": "89",
                "Mencao": "SR",
            },
            {
                "matricula": "200000004",
                "nome": "Eva Ficticia",
                "email": "eva@exemplo.local",
                "Frequencia (%)": "95",
                "NotaFinal": "75",
                "Mencao": "MS",
            },
        ]
    ).to_csv(base_notas, index=False, encoding="utf-8-sig")

    candidata_app = base_dir / "candidata_app.csv"
    pd.DataFrame(
        [
            # Exato (R1): Ana -> 89 (8.9 -> 9.0 SS)
            {
                "matricula": "001234567",
                "nome": "Ana Exemplo",
                "email": "ana@exemplo.local",
                "nota_parcial_100": "89",
            },
            # 1 digito divergente (R6_ID_PROXIMO): Bruno -> 69 (6.9 -> 7.0 MS)
            {
                "matricula": "200000009",
                "nome": "Bruno Sintetico",
                "email": "bruno.alt@exemplo.local",
                "nota_parcial_100": "69",
            },
        ]
    ).to_csv(candidata_app, index=False, encoding="utf-8-sig")

    lista_oficial = base_dir / "lista_oficial.csv"
    pd.DataFrame(
        [
            {"MATRICULA": "001234567", "NOME": "Ana Exemplo"},
            {"MATRICULA": "200000001", "NOME": "Bruno Sintetico"},
            {"MATRICULA": "200000002", "NOME": "Carla Teste"},
            {"MATRICULA": "200000003", "NOME": "Davi Modelo"},
            {"MATRICULA": "200000004", "NOME": "Eva Ficticia"},
        ]
    ).to_csv(lista_oficial, index=False, encoding="utf-8-sig")

    return {
        "pdf": pdf_path,
        "lote_a_csv": lote_a_csv,
        "lote_b_csv": lote_b_csv,
        "lote_c_xlsx": lote_c_xlsx,
        "base_notas": base_notas,
        "candidata_app": candidata_app,
        "lista_oficial": lista_oficial,
    }
