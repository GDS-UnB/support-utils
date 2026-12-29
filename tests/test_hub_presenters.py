"""Testes headless dos Presenters MVP do Hub Grafico (sem exigir display/janela)."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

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
    assert "não foi encontrado" in err_nf.what_happened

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
    assert "já existe outro candidato aprovado" in conflict.lower()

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


def test_task_runner_queued_thread_and_process_workers(tmp_path: Path) -> None:
    import queue
    import threading
    import time

    from support_utils.hub.presenters.workers import run_pdf_conversion_worker, run_reconcile_worker

    # 1. Queued thread: progress + done
    runner = TaskRunner()
    runner.run_queued_thread(lambda prog, _c: (prog(1, 2, "metade"), prog(2, 2, "fim"), "ok")[-1])
    events = []
    for _ in range(40):
        events.extend(runner.poll_events())
        if any(e.kind == "done" for e in events):
            break
        time.sleep(0.05)
    assert any(e.kind == "progress" and e.message == "metade" for e in events)
    assert any(e.kind == "done" and e.payload == "ok" for e in events)
    runner.cleanup()

    # 2. Queued thread: error
    runner.run_queued_thread(lambda _p, _c: (_ for _ in ()).throw(ValueError("falha teste")))
    err_events = []
    for _ in range(40):
        err_events.extend(runner.poll_events())
        if any(e.kind == "error" for e in err_events):
            break
        time.sleep(0.05)
    assert any(e.kind == "error" for e in err_events)
    runner.cleanup()

    # 3. Direct worker coverage (deterministic, in-process queues)
    q_pdf: queue.Queue[object] = queue.Queue()
    ev_pdf = threading.Event()
    run_pdf_conversion_worker(
        input_path=str(tmp_path / "missing.pdf"),
        output_dir="",
        output_format="csv",
        strategy="default",
        deduplicate_headers=True,
        event_queue=q_pdf,
        cancel_event=ev_pdf,
    )
    pdf_items = []
    while not q_pdf.empty():
        pdf_items.append(q_pdf.get_nowait())
    assert any(getattr(x, "kind", "") == "error" for x in pdf_items)

    p_csv = tmp_path / "p.csv"
    c_csv = tmp_path / "c.csv"
    p_csv.write_text("matricula,nome,email\n200000001,Ana,ana@exemplo.local\n", encoding="utf-8-sig")
    c_csv.write_text(
        "matricula,nome,email,nota_parcial_10\n200000001,Ana,ana@exemplo.local,8.9\n", encoding="utf-8-sig"
    )
    q_rec: queue.Queue[object] = queue.Queue()
    ev_rec = threading.Event()
    run_reconcile_worker(
        principal_path=str(p_csv),
        candidate_path=str(c_csv),
        reference_path="",
        output_dir=str(tmp_path / "rec_out"),
        report_name="worker_rec",
        filter_active=False,
        use_gds_sr_preset=False,
        event_queue=q_rec,
        cancel_event=ev_rec,
    )
    rec_items = []
    while not q_rec.empty():
        rec_items.append(q_rec.get_nowait())
    assert any(getattr(x, "kind", "") == "progress" for x in rec_items)
    done_rec = [x for x in rec_items if getattr(x, "kind", "") == "done"]
    assert len(done_rec) == 1

    # 4. Real spawned process execution via TaskRunner.run_in_process
    runner.run_in_process(
        run_pdf_conversion_worker,
        {
            "input_path": str(tmp_path / "nao_existe.pdf"),
            "output_dir": "",
            "output_format": "csv",
            "strategy": "default",
            "deduplicate_headers": True,
        },
    )
    proc_events = []
    for _ in range(120):
        proc_events.extend(runner.poll_events())
        if any(e.kind in ("done", "error", "cancelled") for e in proc_events):
            break
        time.sleep(0.05)
    runner.cleanup()
    assert any(e.kind == "error" for e in proc_events)


def test_union_presenter_homonyms_and_approval_decision_detail(tmp_path: Path) -> None:
    dir_a = tmp_path / "evt_a"
    dir_b = tmp_path / "evt_b"
    dir_a.mkdir()
    dir_b.mkdir()
    fa = dir_a / "lista.csv"
    fb = dir_b / "lista.csv"
    fa.write_text("Matrícula,NOME\n211034567,Ana\n221098765,Bruno\n", encoding="utf-8-sig")
    fb.write_text("Mat.,nome completo\n201011122,Carla\n231044455,Davi\n", encoding="utf-8-sig")

    u = UnionPresenter()
    loaded = u.load_files([fa, fb])
    assert loaded[0].label != loaded[1].label
    assert u.state.final_columns == ["MATRICULA", "NOME"]
    u.move_column_position(0, 1)
    assert u.state.final_columns == ["NOME", "MATRICULA"]

    # ApprovalPresenter.get_decision_detail
    base = tmp_path / "base_notas.csv"
    base.write_text("matricula,nome,NotaFinal\n200000001,Ana Exemplo,0.0\n", encoding="utf-8-sig")
    ap = ApprovalPresenter()
    ap.load_base(base)
    ap.decisions = [
        ApprovalDecision(
            target_key="200000001",
            target_name="Ana Exemplo",
            candidate_row={
                "identificador_principal": "200000001",
                "identificador_candidata": "200000009",
                "nome_principal": "Ana Exemplo",
                "nome_candidata": "Ana Exemplo",
                "email_principal": "ana@exemplo.local",
                "email_candidata": "ana.alt@exemplo.local",
                "nota_parcial_10": "8.9",
                "TIPO_DIVERGENCIA_ID": "ERRO_DIGITACAO_1_DIGITO",
                "OUTROS_REGISTROS_ASSOCIADOS": "Nenhum",
                "qtd_quizzes_realizados": "5",
            },
            decision="PENDENTE",
            source_tier="REVISAO_MANUAL",
            rule="R6_ID_PROXIMO",
            confidence=88.0,
            explanation="Nome identico com 1 digito divergente na matricula.",
        )
    ]

    detail = ap.get_decision_detail(
        0, key_column="matricula", target_column="NotaFinal", source_column="nota_parcial_10"
    )
    assert detail.id_differs is True
    assert detail.name_differs is False
    assert detail.email_differs is True
    assert detail.base_row_found is True
    assert detail.update_preview == ("NotaFinal", "0.0", "8.9")
    assert ("qtd_quizzes_realizados", "5") in detail.extra_fields
    assert detail.divergence_type == "ERRO_DIGITACAO_1_DIGITO"

    with pytest.raises(IndexError):
        ap.get_decision_detail(99)


def test_workers_success_error_cancel_and_reconcile_gds_preset(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import queue
    import threading

    from support_utils.hub.presenters import workers
    from support_utils.pdf_converter import BatchConversionResult, FileConversionResult

    # PDF worker: done & cancelled
    class _StubPdfPresenter:
        def convert(self, **kwargs):
            if kwargs["cancel_event"].is_set():
                return BatchConversionResult(files=())
            kwargs["on_progress"](1, 1, "feito")
            return BatchConversionResult(
                files=(FileConversionResult(pdf_path=tmp_path / "a.pdf", total_pages=1, total_rows=1),)
            )

    monkeypatch.setattr(workers, "PdfPresenter", _StubPdfPresenter)
    q1: queue.Queue[object] = queue.Queue()
    workers.run_pdf_conversion_worker(
        input_path="a.pdf",
        output_dir="",
        output_format="csv",
        strategy="default",
        deduplicate_headers=True,
        event_queue=q1,
        cancel_event=threading.Event(),
    )
    items1 = []
    while not q1.empty():
        items1.append(q1.get_nowait())
    assert any(getattr(x, "kind", "") == "done" for x in items1)

    q2: queue.Queue[object] = queue.Queue()
    ev2 = threading.Event()
    ev2.set()
    workers.run_pdf_conversion_worker(
        input_path="a.pdf",
        output_dir="",
        output_format="csv",
        strategy="default",
        deduplicate_headers=True,
        event_queue=q2,
        cancel_event=ev2,
    )
    assert getattr(q2.get_nowait(), "kind", "") == "cancelled"

    # Reconcile worker: error & cancelled
    q3: queue.Queue[object] = queue.Queue()
    workers.run_reconcile_worker(
        principal_path="",
        candidate_path="",
        reference_path="",
        output_dir="",
        report_name="r",
        filter_active=False,
        use_gds_sr_preset=False,
        event_queue=q3,
        cancel_event=threading.Event(),
    )
    assert getattr(q3.get_nowait(), "kind", "") == "error"

    q4: queue.Queue[object] = queue.Queue()
    ev4 = threading.Event()
    ev4.set()
    workers.run_reconcile_worker(
        principal_path="x",
        candidate_path="y",
        reference_path="",
        output_dir="z",
        report_name="r",
        filter_active=False,
        use_gds_sr_preset=False,
        event_queue=q4,
        cancel_event=ev4,
    )
    assert getattr(q4.get_nowait(), "kind", "") == "cancelled"

    # ReconcilePresenter with reference_path + GDS preset
    p_csv = tmp_path / "sr.csv"
    c_csv = tmp_path / "meta.csv"
    r_csv = tmp_path / "ref.csv"
    p_csv.write_text(
        "matricula,nome,NotaFinal,Frequencia (%),Mencao\n200000001,Ana,0.0,85,SR\n",
        encoding="utf-8-sig",
    )
    c_csv.write_text(
        "matricula_limpa,nome,email,nota_parcial_100,nota_parcial_10,qtd_quizzes_realizados,semanas_reportadas,total_reportes,usuario_id,identificador_externo\n"
        "200000001,Ana,ana@unb.br,85,8.5,3,2,1,u1,ext1\n",
        encoding="utf-8-sig",
    )
    r_csv.write_text("MATRÍCULA,NOME\n200000001,Ana\n", encoding="utf-8-sig")
    rec_res, _ = ReconcilePresenter().run(
        principal_path=str(p_csv),
        candidate_path=str(c_csv),
        reference_path=str(r_csv),
        output_dir=str(tmp_path / "out_gds"),
        use_gds_sr_preset=True,
    )
    assert rec_res.stats["confirmados_total"] == 1


def test_union_presenter_parse_order_reorder_and_undo(tmp_path: Path) -> None:
    from support_utils.hub.presenters import parse_order_input

    assert parse_order_input("1", 3) == 0
    assert parse_order_input("#3", 3) == 2
    assert parse_order_input(" 2 ", 3) == 1
    assert parse_order_input("0", 3) is None
    assert parse_order_input("5", 3) is None
    assert parse_order_input("abc", 3) is None
    assert parse_order_input("", 3) is None
    assert parse_order_input("1", 0) is None

    e1 = tmp_path / "u1.csv"
    e2 = tmp_path / "u2.csv"
    e1.write_text("COL_A,COL_B,COL_C\n1,2,3\n", encoding="utf-8-sig")
    e2.write_text("COL_A,COL_B,COL_C\n4,5,6\n", encoding="utf-8-sig")

    presenter = UnionPresenter()
    presenter.load_files([e1, e2])
    assert presenter.can_undo is False
    assert presenter.undo() is False

    # Reordenar mesma posicao ou fora da faixa retorna False
    assert presenter.reorder_column_position(1, 1) is False
    assert presenter.reorder_column_position(-1, 1) is False
    assert presenter.reorder_column_position(0, 9) is False

    # Mover 2 -> 0
    assert presenter.reorder_column_position(2, 0) is True
    assert presenter.state.final_columns == ["COL C", "COL A", "COL B"]
    assert presenter.state.file_bindings["u1.csv"] == ["COL_C", "COL_A", "COL_B"]
    assert presenter.can_undo is True

    # Mover 0 -> 2
    assert presenter.reorder_column_position(0, 2) is True
    assert presenter.state.final_columns == ["COL A", "COL B", "COL C"]
    assert presenter.undo() is True
    assert presenter.state.final_columns == ["COL C", "COL A", "COL B"]

    # Desfazer remocao
    presenter.remove_column_position(1)
    assert presenter.state.final_columns == ["COL C", "COL B"]
    assert presenter.undo() is True
    assert presenter.state.final_columns == ["COL C", "COL A", "COL B"]


def test_parse_ui_scale_env_and_new_presenter_ux_features(tmp_path: Path) -> None:
    from decimal import Decimal

    from support_utils.hub.presenters import (
        count_blocked_by_frequency,
        detect_gds_columns,
        parse_ui_scale_env,
    )

    # 1. parse_ui_scale_env
    assert parse_ui_scale_env(None) is None
    assert parse_ui_scale_env("") is None
    assert parse_ui_scale_env("abc") is None
    assert parse_ui_scale_env("0") is None
    assert parse_ui_scale_env("-1") is None
    assert parse_ui_scale_env("0.3") == 0.7
    assert parse_ui_scale_env("3.5") == 2.0
    assert parse_ui_scale_env("1,25") == 1.25

    # 2. ApprovalPresenter: filter_decisions (6 modos, busca sem acento, paginacao, indices reais)
    base = tmp_path / "base_appr.csv"
    base.write_text("matricula,nome,NotaFinal\n200000001,Ana,0\n", encoding="utf-8-sig")
    ap = ApprovalPresenter()
    assert ap.validate_before_export("matricula", "NotaFinal", "nota") is not None
    ap.load_base(base)
    ap.decisions = [
        ApprovalDecision(
            "200000001", "João Silva", {"email_candidata": "joao@unb.br"}, "APROVAR", "ALTA_CONFIANCA", "R1"
        ),
        ApprovalDecision("200000002", "Maria Souza", {}, "APROVAR", "ALTA_CONFIANCA", "R1"),
        ApprovalDecision(
            "200000003",
            "Carlos José",
            {"email_principal": "carlos@unb.br"},
            "PENDENTE",
            "REVISAO_MANUAL",
            "R6",
        ),
        ApprovalDecision("200000004", "Pedro Lima", {}, "REJEITAR", "REVISAO_MANUAL", "R8"),
    ]
    assert ap.validate_before_export("matricula", "NotaFinal", "nota") is None
    assert ap.validate_before_export("", "NotaFinal", "nota") is not None

    rev_page, total_rev, pages_rev = ap.filter_decisions(mode="revisao", page=1, page_size=1)
    assert total_rev == 2
    assert pages_rev == 2
    assert rev_page[0][0] == 2  # PENDENTE + REVISAO_MANUAL vem primeiro com indice real 2

    pend_page, total_pend, _ = ap.filter_decisions(mode="pendentes")
    assert total_pend == 1 and pend_page[0][0] == 2
    alta_page, total_alta, _ = ap.filter_decisions(mode="alta")
    assert total_alta == 2 and {i for i, _ in alta_page} == {0, 1}
    appr_page, total_appr, _ = ap.filter_decisions(mode="aprovados")
    assert total_appr == 2 and {i for i, _ in appr_page} == {0, 1}
    rej_page, total_rej, _ = ap.filter_decisions(mode="rejeitados")
    assert total_rej == 1 and rej_page[0][0] == 3

    search_res, total_s, _ = ap.filter_decisions(mode="todos", query="jose")
    assert total_s == 1 and search_res[0][0] == 2

    order = [2, 3, 0, 1]
    assert ap.next_index_in_order(2, order, 1) == 3
    assert ap.next_index_in_order(2, order, -1) is None
    assert ap.next_index_in_order(99, order, 1) is None

    # 3. GdsPresenter: detect_gds_columns, count_blocked_by_frequency, validate_before_export
    detected = detect_gds_columns(["Mat.", "Nome do Aluno", "Freq.", "Nota Final", "Menção Final"])
    assert detected["grade"] == "Nota Final"
    assert detected["frequency"] == "Freq."
    assert detected["mention"] == "Menção Final"
    assert detected["id"] == "Mat."
    assert detected["name"] == "Nome do Aluno"

    gds = GdsPresenter()
    assert gds.validate_before_export("Nota Final") is not None
    notas = tmp_path / "gds_ux.csv"
    pd.DataFrame(
        [
            {"matricula": "200000001", "nome": "Ana", "Freq.": "60", "Nota Final": "8.9", "Menção": "SR"},
            {"matricula": "200000002", "nome": "Bruno", "Freq.": "90", "Nota Final": "8.9", "Menção": "MS"},
        ]
    ).to_csv(notas, index=False, encoding="utf-8-sig")
    gds.load_file(notas)
    assert gds.validate_before_export("") is not None
    assert gds.validate_before_export("Nota Final") is None
    prev = gds.preview(grade_column="Nota Final", frequency_column="Freq.", mention_column="Menção")
    assert count_blocked_by_frequency(prev, Decimal("75.0")) == 1

    # 4. UnionPresenter: add_files (cumulativo + dedup), remove_file, clear_files
    f1 = tmp_path / "ev1.csv"
    f2 = tmp_path / "ev2.csv"
    f1.write_text("NOME,MATRICULA\nAna,200000001\n", encoding="utf-8-sig")
    f2.write_text("NOME,MATRICULA\nBruno,200000002\n", encoding="utf-8-sig")
    u = UnionPresenter()
    assert len(u.add_files([f1])) == 1
    assert len(u.add_files([f1, f2])) == 1  # f1 ja existia, adiciona apenas f2
    assert len(u.state.tables) == 2
    assert u.remove_file("inexistente.csv") is False
    assert u.remove_file("ev1.csv") is True
    assert len(u.state.tables) == 1
    u.clear_files()
    assert len(u.state.tables) == 0
    assert u.state.final_columns == []


def test_dpi_scale_font_geometry_and_zoom_helpers() -> None:
    from support_utils.hub.presenters import (
        clamp_window_geometry,
        compute_effective_scale,
        nearest_zoom_label,
        parse_zoom_label,
        scaled_pixel_font_size,
    )

    assert compute_effective_scale(96.0, 1.0) == pytest.approx(1.0)
    assert compute_effective_scale(120.0, 1.0) == pytest.approx(1.25)
    assert compute_effective_scale(120.0, 1.1) == pytest.approx(1.375)
    assert compute_effective_scale(0.0, 1.0) == pytest.approx(1.0)
    assert compute_effective_scale(96.0, -2.0) == pytest.approx(1.0)
    assert compute_effective_scale(384.0, 1.0) == pytest.approx(2.5)
    assert compute_effective_scale(48.0, 0.8) == pytest.approx(0.7)

    assert scaled_pixel_font_size(12, 1.0) == -12
    assert scaled_pixel_font_size(12, 1.25) == -15
    assert scaled_pixel_font_size(6, 0.5, minimum_px=9) == -9
    assert scaled_pixel_font_size(-13, 1.0) == -13

    assert clamp_window_geometry(1400, 900, 1360, 720) == (1336, 672)
    assert clamp_window_geometry(700, 400, 1920, 1040) == (880, 560)
    assert clamp_window_geometry(1120, 680, 1920, 1040) == (1120, 680)
    assert clamp_window_geometry(1000, 700, 640, 480) == (616, 432)

    assert parse_zoom_label("90%") == pytest.approx(0.9)
    assert parse_zoom_label("125%") == pytest.approx(1.25)
    assert parse_zoom_label("1,10") == pytest.approx(1.1)
    assert parse_zoom_label("invalido") == pytest.approx(1.0)
    assert parse_zoom_label("-10%") == pytest.approx(1.0)
    assert parse_zoom_label("") == pytest.approx(1.0)

    assert nearest_zoom_label(0.92) == "90%"
    assert nearest_zoom_label(1.02) == "100%"
    assert nearest_zoom_label(1.09) == "110%"
    assert nearest_zoom_label(1.4) == "125%"
    assert nearest_zoom_label(0.0) == "100%"
