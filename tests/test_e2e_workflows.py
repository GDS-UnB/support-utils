"""Testes de integracao e ponta a ponta (E2E) com arquivos sinteticos reais em disco."""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

import openpyxl
import pytest

from support_utils.hub.presenters import (
    ApprovalPresenter,
    GdsPresenter,
    PdfPresenter,
    ReconcilePresenter,
    TaskRunner,
    UnionPresenter,
    count_blocked_by_frequency,
)
from support_utils.hub.presenters.workers import run_pdf_conversion_worker
from support_utils.pdf_converter import facade as pdf_facade
from support_utils.reconciler import ApprovalDecision, FieldUpdateSpec
from support_utils.reconciler import facade as rec_facade
from support_utils.unifier import facade as uni_facade
from support_utils.workflows.disciplina_gds import ClosingOptions
from tests.helpers_synthetic import create_semester_dataset

REPO_ROOT = Path(__file__).resolve().parent.parent


def _run_cli(args: list[str]) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "PYTHONPATH": str(REPO_ROOT / "src")}
    return subprocess.run(
        [sys.executable, "-m", "support_utils", *args],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


@pytest.mark.e2e
def test_e2e_full_semester_pipeline_pdf_to_gds_excel(tmp_path: Path) -> None:
    ds = create_semester_dataset(tmp_path / "inputs")
    base_bytes_before = ds["base_notas"].read_bytes()

    # 1. PDF binario real (pdfplumber) -> CSV UTF-8 BOM preservando zero a esquerda
    pdf_out_dir = tmp_path / "01_pdf_csv"
    batch = PdfPresenter().convert(str(ds["pdf"]), str(pdf_out_dir), output_format="csv")
    assert batch.succeeded == 1
    pdf_csv = next(pdf_out_dir.glob("*.csv"))
    raw_pdf_csv = pdf_csv.read_bytes()
    assert raw_pdf_csv.startswith(b"\xef\xbb\xbf")
    assert b"001234567" in raw_pdf_csv

    # 2. UNION heterogeneo (CSV PDF + CSV cp1252 ';' abreviado + homonimo + XLSX)
    union_out_dir = tmp_path / "02_union"
    uni = UnionPresenter()
    loaded = uni.load_files([pdf_csv, ds["lote_a_csv"], ds["lote_b_csv"], ds["lote_c_xlsx"]])
    assert len(loaded) == 4
    labels = [t.label for t in uni.state.tables]
    assert len(set(labels)) == 4  # homonimos desambiguados
    uni.auto_align()
    assert "MATRICULA" in uni.state.final_columns

    uni_result, uni_files = uni.execute(
        output_dir=str(union_out_dir),
        output_format="xlsx",
        remove_duplicates=True,
        dedup_column="MATRICULA",
    )
    assert uni_files[0].exists()
    # 7 linhas unicas (Ana duplicada no lote_b foi deduplicada)
    assert len(uni_result.valid_df) == 7
    assert "001234567" in set(uni_result.valid_df["MATRICULA"].astype(str))

    # 3. Reconciliador multi-sinal -> relatorio Excel real
    rec_out_dir = tmp_path / "03_reconciliacao"
    rec_res, report_xlsx = ReconcilePresenter().run(
        principal_path=str(ds["base_notas"]),
        candidate_path=str(ds["candidata_app"]),
        reference_path=str(ds["lista_oficial"]),
        output_dir=str(rec_out_dir),
        report_name="relatorio_e2e",
    )
    assert report_xlsx.exists()
    assert rec_res.stats["confirmados_total"] >= 1

    # 4. Aprovacao interativa + guarda anti-conflito + auditoria
    ap = ApprovalPresenter()
    ap.load_base(ds["base_notas"])
    ap.load_reconciliation(report_xlsx, approve_high_confidence=True)
    # Garante aprovacao manual do caso R6 (Bruno) se estiver pendente
    for idx, dec in enumerate(ap.decisions):
        if dec.target_key == "200000001" and dec.decision != "APROVAR":
            assert ap.set_decision(idx, "APROVAR") is None

    src_cols = ap.available_source_columns()
    src_col = "nota_parcial_100" if "nota_parcial_100" in src_cols else "valor_prioridade_candidata"
    assert src_col in src_cols

    # Injeta candidato concorrente sintetico para validar guarda anti-conflito na mesma jornada
    extra_idx = len(ap.decisions)
    ap.decisions.append(
        ApprovalDecision(
            target_key="001234567",
            target_name="Ana Exemplo",
            candidate_row={src_col: "50"},
            decision="PENDENTE",
            source_tier="REVISAO_MANUAL",
            rule="R8_SIMULACAO_CONFLITO",
        )
    )
    assert ap.set_decision(extra_idx, "APROVAR") is not None
    assert ap.set_decision(extra_idx, "REJEITAR") is None

    corrected_xlsx = tmp_path / "04_aprovacao" / "Base_CORRIGIDA.xlsx"
    ap_res, saved_corrected = ap.apply_and_export(
        key_column="matricula",
        field_updates=[FieldUpdateSpec(target_column="NotaFinal", source_column=src_col)],
        output_path=corrected_xlsx,
    )
    assert saved_corrected.exists()
    assert ap_res.stats["registros_atualizados"] == 2
    assert ds["base_notas"].read_bytes() == base_bytes_before  # entrada imutavel

    wb_corr = openpyxl.load_workbook(saved_corrected)
    assert "Base_Corrigida" in wb_corr.sheetnames
    assert "Auditoria_Alteracoes" in wb_corr.sheetnames
    ws_corr = wb_corr["Base_Corrigida"]
    mat_values = {str(ws_corr.cell(row=r, column=1).value): r for r in range(2, ws_corr.max_row + 1)}
    assert "001234567" in mat_values
    assert ws_corr.cell(row=mat_values["001234567"], column=1).number_format == "@"
    wb_corr.close()

    # 5. Fechamento GDS: abre diretamente Base_CORRIGIDA.xlsx (auto-seleciona aba Base_Corrigida)
    gds = GdsPresenter()
    gds_cols = gds.load_file(saved_corrected)
    assert "NotaFinal" in gds_cols
    prev_raw = gds.preview(grade_column="NotaFinal", scale_mode="manter_0_10", tolerance_str="0.1")
    assert prev_raw.probable_0_100_detected is True

    prev_conv = gds.preview(
        grade_column="NotaFinal",
        frequency_column="Frequencia (%)",
        mention_column="Mencao",
        scale_mode="converter_0_100_para_0_10",
        tolerance_str="0.1",
    )
    assert count_blocked_by_frequency(prev_conv, ClosingOptions().min_frequency) == 1
    candidates_by_id = {c.student_id: c for c in prev_conv.rounding_candidates}
    assert candidates_by_id["001234567"].final_mention == "SS"
    assert candidates_by_id["200000001"].final_mention == "MS"
    assert candidates_by_id["200000002"].final_mention == "MM"

    final_xlsx = tmp_path / "05_gds" / "Fechamento_GDS_FINAL.xlsx"
    opts = ClosingOptions(
        grade_column="NotaFinal",
        frequency_column="Frequencia (%)",
        mention_column="Mencao",
        scale_mode="converter_0_100_para_0_10",
    )
    gds_res, saved_final = gds.apply_and_export(
        opts,
        final_xlsx,
        excluded_row_indices=(2,),  # Carla Teste excluida manualmente do arredondamento
    )
    assert saved_final.exists()
    assert gds_res.stats["arredondamentos_aplicados"] == 2

    wb_final = openpyxl.load_workbook(saved_final)
    assert "Notas_Finais" in wb_final.sheetnames
    assert "Auditoria_Fechamento" in wb_final.sheetnames
    ws_final = wb_final["Notas_Finais"]
    header_idx = {str(ws_final.cell(row=1, column=c).value): c for c in range(1, ws_final.max_column + 1)}
    rows_by_mat = {
        str(ws_final.cell(row=r, column=header_idx["matricula"]).value): r
        for r in range(2, ws_final.max_row + 1)
    }
    assert ws_final.cell(row=rows_by_mat["001234567"], column=header_idx["matricula"]).number_format == "@"
    assert ws_final.cell(row=rows_by_mat["001234567"], column=header_idx["Mencao"]).value == "SS"
    assert ws_final.cell(row=rows_by_mat["200000001"], column=header_idx["Mencao"]).value == "MS"
    assert ws_final.cell(row=rows_by_mat["200000002"], column=header_idx["Mencao"]).value == "MI"
    assert ws_final.cell(row=rows_by_mat["200000003"], column=header_idx["Mencao"]).value == "SR"
    wb_final.close()


@pytest.mark.integration
def test_integration_cli_subprocess_and_all_config_presets(tmp_path: Path) -> None:
    ds = create_semester_dataset(tmp_path / "cli_data")

    help_proc = _run_cli(["--help"])
    assert help_proc.returncode == 0
    assert "Comandos disponiveis" in help_proc.stdout

    pdf_out = tmp_path / "cli_pdf"
    pdf_proc = _run_cli(["pdf", "--input", str(ds["pdf"]), "--output-dir", str(pdf_out), "--formato", "csv"])
    assert pdf_proc.returncode == 0, pdf_proc.stderr
    assert any(pdf_out.glob("*.csv"))

    uni_in = tmp_path / "cli_uni_in"
    uni_in.mkdir()
    (uni_in / "a.csv").write_text("NOME,MATRICULA\nAna Exemplo,200000001\n", encoding="utf-8-sig")
    (uni_in / "b.csv").write_text("NOME,MATRICULA\nBruno Sintetico,200000002\n", encoding="utf-8-sig")
    uni_out = tmp_path / "cli_uni_out"
    uni_proc = _run_cli(["unificar", "--input-dir", str(uni_in), "--output-dir", str(uni_out)])
    assert uni_proc.returncode == 0, uni_proc.stderr
    assert any(uni_out.glob("*.xlsx"))

    gds_out = tmp_path / "cli_gds.xlsx"
    gds_proc = _run_cli(
        [
            "gds",
            "--input",
            str(ds["base_notas"]),
            "--scale-mode",
            "converter_0_100_para_0_10",
            "--output",
            str(gds_out),
        ]
    )
    assert gds_proc.returncode == 0, gds_proc.stderr
    assert gds_out.exists()

    # Valida todos os 8 presets JSON em configs/
    pdf_cfgs = sorted((REPO_ROOT / "configs" / "pdf_converter").glob("*.json"))
    uni_cfgs = sorted((REPO_ROOT / "configs" / "unifier").glob("*.json"))
    rec_cfgs = sorted((REPO_ROOT / "configs" / "reconciler").glob("*.json"))
    assert len(pdf_cfgs) + len(uni_cfgs) + len(rec_cfgs) == 8

    for cfg_path in pdf_cfgs:
        loaded = pdf_facade.load_json_config(cfg_path)
        assert isinstance(loaded, dict) and loaded
    for cfg_path in uni_cfgs:
        loaded = uni_facade.load_json_config(cfg_path)
        opts = uni_facade.options_from_config(loaded)
        assert opts.output_format in ("csv", "xlsx", "ambos")
    for cfg_path in rec_cfgs:
        loaded = rec_facade.load_config(cfg_path)
        assert "arquivos" in loaded


@pytest.mark.integration
def test_integration_process_worker_real_pdf_spawn(tmp_path: Path) -> None:
    ds = create_semester_dataset(tmp_path / "spawn_in")
    out_dir = tmp_path / "spawn_out"

    runner = TaskRunner()
    runner.run_in_process(
        run_pdf_conversion_worker,
        {
            "input_path": str(ds["pdf"]),
            "output_dir": str(out_dir),
            "output_format": "csv",
            "strategy": "default",
            "deduplicate_headers": True,
        },
    )
    events = []
    for _ in range(200):
        events.extend(runner.poll_events())
        if any(e.kind in ("done", "error", "cancelled") for e in events):
            break
        time.sleep(0.05)
    runner.cleanup()

    assert any(e.kind == "progress" for e in events)
    assert any(e.kind == "done" for e in events), events
    csv_files = list(out_dir.glob("*.csv"))
    assert len(csv_files) == 1
    assert "001234567" in csv_files[0].read_text(encoding="utf-8-sig")
