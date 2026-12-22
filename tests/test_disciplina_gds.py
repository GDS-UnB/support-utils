"""Testes unitarios da camada da Disciplina GDS (UnB)."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import openpyxl
import pandas as pd
import pytest

from support_utils.workflows.disciplina_gds import (
    BoundaryRoundingPolicy,
    ClosingOptions,
    DisciplinaClosingFacade,
    UnbGradingPolicy,
    detect_probable_0_100_scale,
    get_gds_eventos_unification_preset,
    get_gds_pdf_preset,
    get_gds_sr_reconciliation_preset,
)


def test_unb_grading_policy_all_bands_and_frequency_guard() -> None:
    policy = UnbGradingPolicy(min_frequency=Decimal("75.0"))
    assert policy.evaluate_mention(Decimal("9.5"), Decimal("70.0")) == "SR"
    assert policy.evaluate_mention(Decimal("0.0"), Decimal("90.0")) == "SR"
    assert policy.evaluate_mention(Decimal("0.1"), Decimal("80.0")) == "II"
    assert policy.evaluate_mention(Decimal("2.9"), Decimal("80.0")) == "II"
    assert policy.evaluate_mention(Decimal("3.0"), Decimal("80.0")) == "MI"
    assert policy.evaluate_mention(Decimal("4.9"), Decimal("80.0")) == "MI"
    assert policy.evaluate_mention(Decimal("5.0"), Decimal("80.0")) == "MM"
    assert policy.evaluate_mention(Decimal("6.9"), Decimal("80.0")) == "MM"
    assert policy.evaluate_mention(Decimal("7.0"), Decimal("80.0")) == "MS"
    assert policy.evaluate_mention(Decimal("8.9"), Decimal("80.0")) == "MS"
    assert policy.evaluate_mention(Decimal("9.0"), Decimal("75.0")) == "SS"


def test_boundary_rounding_exact_decimal_all_four_boundaries() -> None:
    rounding = BoundaryRoundingPolicy(tolerance=Decimal("0.1"))
    for raw, expected in [
        ("2.9", "3.0"),
        ("4.9", "5.0"),
        ("6.9", "7.0"),
        ("8.9", "9.0"),
    ]:
        new_grade, did_round, _ = rounding.apply(Decimal(raw), Decimal("80.0"), Decimal("75.0"))
        assert did_round is True
        assert new_grade == Decimal(expected)

    # 8.8 com tolerancia 0.1 nao muda; com 0.2 muda para 9.0
    g_no, r_no, _ = rounding.apply(Decimal("8.8"), Decimal("80.0"), Decimal("75.0"))
    assert r_no is False
    assert g_no == Decimal("8.8")

    rounding_02 = BoundaryRoundingPolicy(tolerance=Decimal("0.2"))
    g_yes, r_yes, _ = rounding_02.apply(Decimal("8.8"), Decimal("80.0"), Decimal("75.0"))
    assert r_yes is True
    assert g_yes == Decimal("9.0")

    # Guarda de frequencia < 75% e nota zero
    g_freq, r_freq, _ = rounding.apply(Decimal("8.9"), Decimal("74.9"), Decimal("75.0"))
    assert r_freq is False
    assert g_freq == Decimal("8.9")

    g_zero, r_zero, _ = rounding.apply(Decimal("0.0"), Decimal("100.0"), Decimal("75.0"))
    assert r_zero is False
    assert g_zero == Decimal("0.0")

    with pytest.raises(ValueError, match="negativa"):
        BoundaryRoundingPolicy(tolerance=Decimal("-0.1"))


def test_scale_detection_conversion_and_manual_exclusion(tmp_path: Path) -> None:
    df = pd.DataFrame(
        [
            {
                "matricula": "200000001",
                "nome": "Ana SS",
                "Frequencia (%)": "90",
                "NotaFinal": "89",
                "Mencao": "MS",
            },
            {
                "matricula": "200000002",
                "nome": "Bruno Excluido",
                "Frequencia (%)": "90",
                "NotaFinal": "69",
                "Mencao": "MM",
            },
            {
                "matricula": "200000003",
                "nome": "Carla Falta",
                "Frequencia (%)": "60",
                "NotaFinal": "89",
                "Mencao": "SR",
            },
        ]
    )
    assert detect_probable_0_100_scale(df["NotaFinal"]) is True
    assert detect_probable_0_100_scale(pd.Series(["0", "8.9", "10.0"])) is False

    opts = ClosingOptions(
        scale_mode="converter_0_100_para_0_10",
        rounding_tolerance=Decimal("0.1"),
        min_frequency=Decimal("75.0"),
    )
    facade = DisciplinaClosingFacade()
    preview = facade.preview_closing(df, opts)
    assert preview.probable_0_100_detected is True
    assert len(preview.rounding_candidates) == 2  # Ana e Bruno (Carla bloqueada por falta)

    result = facade.apply_closing(df, opts, excluded_row_indices=[1])
    assert result.final_df.iloc[0]["NotaFinal"] == "9.00"
    assert result.final_df.iloc[0]["Mencao"] == "SS"
    assert result.final_df.iloc[1]["NotaFinal"] == "6.90"
    assert result.final_df.iloc[1]["Mencao"] == "MM"
    assert result.final_df.iloc[2]["Mencao"] == "SR"
    assert result.stats["arredondamentos_aplicados"] == 1
    assert result.stats["arredondamentos_desmarcados"] == 1

    xlsx = facade.export_closing(result, tmp_path / "fechamento.xlsx")
    wb = openpyxl.load_workbook(xlsx)
    assert wb.sheetnames == ["Resumo", "Notas_Finais", "Auditoria_Fechamento"]

    # Presets independentes
    assert get_gds_pdf_preset()["opcoes"]["estrategia"] == "lattice"
    assert get_gds_eventos_unification_preset()["validations"][0]["preset"] == "matricula_unb_9d"
    assert get_gds_sr_reconciliation_preset()["opcoes"]["filtrar_candidatos_ativos"] is True
