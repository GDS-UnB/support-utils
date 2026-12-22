"""Testes headless dos Presenters MVP do Hub Grafico (sem exigir display/janela)."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from support_utils.hub.presenters import (
    ApprovalPresenter,
    GdsPresenter,
    PdfPresenter,
    ReconcilePresenter,
    TaskRunner,
    UnionPresenter,
    translate_exception,
)
from support_utils.reconciler import ApprovalDecision, FieldUpdateSpec


def test_translate_exception_produces_human_guidance() -> None:
    err_perm = translate_exception(PermissionError("locked"))
    assert "aberto em outro programa" in err_perm.what_happened
    assert "Excel" in err_perm.how_to_fix

    err_nf = translate_exception(FileNotFoundError("arquivo.csv"))
    assert "nao foi encontrado" in err_nf.what_happened

    err_val = translate_exception(ValueError("Campo invalido"))
    assert err_val.what_happened == "Campo invalido"

    err_pwd = translate_exception(RuntimeError("PDF requires password"))
    assert "senha" in err_pwd.what_happened.lower()


def test_pdf_presenter_validation(tmp_path: Path) -> None:
    presenter = PdfPresenter()
    assert presenter.validate_inputs("") is not None
    assert presenter.validate_inputs(str(tmp_path / "nope.pdf")) is not None

    txt_file = tmp_path / "nota.txt"
    txt_file.write_text("oi", encoding="utf-8")
    assert presenter.validate_inputs(str(txt_file)) is not None

    pdf_file = tmp_path / "lista.pdf"
    pdf_file.write_bytes(b"%PDF")
    assert presenter.validate_inputs(str(pdf_file)) is None


def test_union_presenter_positional_alignment_rename_and_duplicate_guard(tmp_path: Path) -> None:
    e1 = tmp_path / "e1.csv"
    e2 = tmp_path / "e2.csv"
    e3 = tmp_path / "e3.csv"
    e1.write_text("NOME,matrícula\nAna,200000001\n", encoding="utf-8-sig")
    e2.write_text("nome completo,matricula\nBruno,200000002\n", encoding="utf-8-sig")
    e3.write_text("Nome Completo,Matricula\nCarla,200000003\n", encoding="utf-8-sig")

    presenter = UnionPresenter()
    loaded = presenter.load_files([e1, e2, e3])
    assert len(loaded) == 3
    assert presenter.state.final_columns == ["NOME", "MATRICULA"]

    # Renomeia manualmente para testar flexibilidade
    presenter.set_final_column_name(0, "Participante")
    presenter.set_final_column_name(1, "RA_UnB")
    preview = presenter.build_preview(include_origin=True)
    assert list(preview.columns) == ["Participante", "RA_UnB", "ORIGEM"]
    assert list(preview["Participante"]) == ["Ana", "Bruno", "Carla"]

    # Bloqueio preventivo de nomes duplicados
    presenter.set_final_column_name(1, "participante")
    assert presenter.validate_before_run(str(tmp_path / "out")) is not None

    # Restaura nome unico e executa
    presenter.set_final_column_name(1, "RA_UnB")
    result, written = presenter.execute(
        output_dir=str(tmp_path / "out"),
        output_format="xlsx",
        validation_preset="matricula_unb_9d",
        validation_column="RA_UnB",
    )
    assert len(result.valid_df) == 3
    assert written[0].exists()


def test_approval_presenter_conflict_guard_and_undo(tmp_path: Path) -> None:
    base = tmp_path / "base.csv"
    base.write_text("matricula,nome,NotaFinal\n200000001,Ana,0\n200000002,Bruno,0\n", encoding="utf-8")

    presenter = ApprovalPresenter()
    cols = presenter.load_base(base)
    assert cols == ["matricula", "nome", "NotaFinal"]
    presenter.decisions = [
        ApprovalDecision("200000001", "Ana", {"nota": "8.5"}, "APROVAR", "ALTA_CONFIANCA", "R1"),
        ApprovalDecision("200000002", "Bruno", {"nota": "7.0"}, "APROVAR", "REVISAO_MANUAL", "R6"),
        ApprovalDecision("200000002", "Bruno", {"nota": "9.0"}, "PENDENTE", "REVISAO_MANUAL", "R8"),
    ]
    conflict = presenter.set_decision(2, "APROVAR")
    assert conflict is not None
    assert "Ja existe outro candidato aprovado" in conflict

    # Desmarca o anterior, aprova o novo e depois desfaz
    assert presenter.set_decision(1, "REJEITAR") is None
    assert presenter.set_decision(2, "APROVAR") is None
    assert presenter.undo_last_decision() is True
    assert presenter.decisions[2].decision == "PENDENTE"

    res, out = presenter.apply_and_export(
        key_column="matricula",
        field_updates=[FieldUpdateSpec(target_column="NotaFinal", source_column="nota")],
        output_path=tmp_path / "corrigida.xlsx",
    )
    assert res.corrected_df.iloc[0]["NotaFinal"] == "8.5"
    assert out.exists()


def test_gds_presenter_detects_scale_and_reconcile_presenter_validates(tmp_path: Path) -> None:
    notas = tmp_path / "notas.csv"
    pd.DataFrame(
        [{"matricula": "200000001", "nome": "Ana", "Frequencia (%)": "90", "NotaFinal": "89", "Mencao": "MS"}]
    ).to_csv(notas, index=False, encoding="utf-8-sig")

    gds = GdsPresenter()
    gds.load_file(notas)
    prev = gds.preview(grade_column="NotaFinal", scale_mode="manter_0_10", tolerance_str="0.1")
    assert prev.probable_0_100_detected is True

    prev_conv = gds.preview(
        grade_column="NotaFinal", scale_mode="converter_0_100_para_0_10", tolerance_str="0.1"
    )
    assert len(prev_conv.rounding_candidates) == 1
    assert prev_conv.rounding_candidates[0].final_mention == "SS"

    rec_pres = ReconcilePresenter()
    assert rec_pres.validate_inputs("", "", "") is not None
    assert rec_pres.validate_inputs(str(notas), str(tmp_path / "x.csv"), str(tmp_path)) is not None


def test_task_runner_and_reconcile_presenter_end_to_end(tmp_path: Path) -> None:
    import threading

    # KeyError and fallback branches in translate_exception
    assert "coluna esperada" in translate_exception(KeyError("col")).what_happened.lower()
    assert "inesperado" in translate_exception(RuntimeError("generic")).what_happened.lower()

    runner = TaskRunner()
    done_ev = threading.Event()
    results: list[object] = []
    runner.run_async(lambda _c: 42, lambda v: (results.append(v), done_ev.set()), lambda e: done_ev.set())
    assert done_ev.wait(timeout=3)
    assert results == [42]

    err_ev = threading.Event()
    errors: list[object] = []
    runner.run_async(
        lambda _c: (_ for _ in ()).throw(ValueError("bad")),
        lambda _v: err_ev.set(),
        lambda e: (errors.append(e), err_ev.set()),
    )
    assert err_ev.wait(timeout=3)
    assert len(errors) == 1
    runner.cancel()
    assert runner.cancel_event.is_set()

    # Full ReconcilePresenter run + ApprovalPresenter load_reconciliation
    p_csv = tmp_path / "principal.csv"
    c_csv = tmp_path / "candidata.csv"
    p_csv.write_text(
        "matricula,nome,email\n200000001,Ana Exemplo,ana@exemplo.local\n",
        encoding="utf-8-sig",
    )
    c_csv.write_text(
        "matricula,nome,email,nota_parcial_10\n200000001,Ana Exemplo,ana@exemplo.local,8.9\n",
        encoding="utf-8-sig",
    )
    rec_pres = ReconcilePresenter()
    res, report_path = rec_pres.run(
        principal_path=str(p_csv),
        candidate_path=str(c_csv),
        reference_path="",
        output_dir=str(tmp_path / "out_rec"),
        report_name="relatorio_teste",
    )
    assert res.stats["confirmados_total"] == 1
    assert report_path.exists()

    app_pres = ApprovalPresenter()
    app_pres.load_base(p_csv)
    app_pres.load_reconciliation(report_path, approve_high_confidence=True)
    assert app_pres.summary_counts()["alta_aprovados"] == 1
    assert len(app_pres.available_source_columns()) > 0
    app_pres.set_all_high_confidence(False)
    assert app_pres.summary_counts()["alta_aprovados"] == 0


def test_union_presenter_add_remove_auto_align_and_pdf_presenter_convert(tmp_path: Path) -> None:
    e1 = tmp_path / "t1.csv"
    e2 = tmp_path / "t2.csv"
    e1.write_text("NOME,ID\nAna,1\n", encoding="utf-8-sig")
    e2.write_text("nome completo,matricula\nBruno,2\n", encoding="utf-8-sig")

    u = UnionPresenter()
    u.load_files([e1, e2])
    u.add_column_position("EXTRA")
    assert "EXTRA" in u.state.final_columns
    u.set_file_binding("t1.csv", len(u.state.final_columns) - 1, None)
    u.remove_column_position(len(u.state.final_columns) - 1)
    u.auto_align()
    assert u.available_presets()

    # PdfPresenter.convert with fake extractor
    from support_utils.pdf_converter import ExtractedTable, ExtractorRegistry, PdfConversionEngine

    class _SimpleExt:
        name = "pdfplumber"

        def get_page_count(self, _p: Path) -> int:
            return 1

        def extract_tables(self, _p: Path, _o: object):
            yield ExtractedTable(page_number=1, rows=(("ID", "NOME"), ("1", "Ana")))

    pdf_file = tmp_path / "sample.pdf"
    pdf_file.write_bytes(b"%PDF")
    reg = ExtractorRegistry().register(_SimpleExt())
    pdf_pres = PdfPresenter(engine=PdfConversionEngine(registry=reg))
    batch = pdf_pres.convert(str(pdf_file), str(tmp_path / "pdf_out"), output_format="csv")
    assert batch.succeeded == 1

    # GdsPresenter apply_and_export
    notas = tmp_path / "gds.csv"
    pd.DataFrame(
        [
            {
                "matricula": "200000001",
                "nome": "Ana",
                "Frequencia (%)": "90",
                "NotaFinal": "8.9",
                "Mencao": "MS",
            }
        ]
    ).to_csv(notas, index=False, encoding="utf-8-sig")
    g = GdsPresenter()
    g.load_file(notas)
    from support_utils.workflows.disciplina_gds import ClosingOptions

    closing_res, closing_path = g.apply_and_export(ClosingOptions(), tmp_path / "gds_final.xlsx")
    assert closing_res.stats["arredondamentos_aplicados"] == 1
    assert closing_path.exists()
