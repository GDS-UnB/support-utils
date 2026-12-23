"""Testes unitarios do pacote unificador (UNION posicional, coalescencia, encoding e presets)."""

from __future__ import annotations

from pathlib import Path

import openpyxl
import pandas as pd
import pytest

from support_utils.unifier import (
    PositionalUnionPlan,
    UnificationEngine,
    UnificationOptions,
    ValidationRuleSpec,
    apply_positional_union,
    export_unification_result,
    suggest_positional_union,
)
from support_utils.unifier.facade import main as cli_main
from support_utils.unifier.facade import options_from_config
from support_utils.unifier.schema import ColumnMapper
from support_utils.unifier.validators import RegexFullMatchValidator


def test_positional_union_three_files_and_blank_column() -> None:
    t1 = pd.DataFrame([{"NOME": "Ana", "matrícula": "200000001"}])
    t2 = pd.DataFrame([{"nome completo": "Bruno", "matricula": "200000002"}])
    t3 = pd.DataFrame([{"Nome Completo": "Carla", "Matricula": "200000003"}])

    plan = PositionalUnionPlan(
        final_columns=("Participante", "RA"),
        file_bindings={
            "evento_1.csv": ("NOME", "matrícula"),
            "evento_2.csv": ("nome completo", "matricula"),
            "evento_3.csv": ("Nome Completo", None),
        },
    )
    merged = apply_positional_union(
        {"evento_1.csv": t1, "evento_2.csv": t2, "evento_3.csv": t3},
        plan,
        include_origin=True,
    )
    assert list(merged.columns) == ["Participante", "RA", "ORIGEM"]
    assert list(merged["Participante"]) == ["Ana", "Bruno", "Carla"]
    assert list(merged["RA"]) == ["200000001", "200000002", ""]
    assert list(merged["ORIGEM"]) == ["evento_1.csv", "evento_2.csv", "evento_3.csv"]


def test_positional_union_rejects_duplicate_final_names() -> None:
    plan = PositionalUnionPlan(
        final_columns=("NOME", "nome"),
        file_bindings={"a.csv": ("col1", "col2")},
    )
    with pytest.raises(ValueError, match="duplicados"):
        plan.validate()


def test_suggest_positional_union_aligns_synonyms() -> None:
    suggested = suggest_positional_union(
        {
            "e1.csv": ["NOME", "matrícula"],
            "e2.csv": ["nome completo", "matricula", "EXTRA"],
        }
    )
    assert suggested.final_columns == ("NOME", "MATRICULA", "EXTRA")
    assert suggested.file_bindings["e1.csv"] == ("NOME", "matrícula", None)
    assert suggested.file_bindings["e2.csv"] == ("nome completo", "matricula", "EXTRA")


def test_column_mapper_coalesces_duplicate_synonyms_safely() -> None:
    df = pd.DataFrame(
        [
            {"MATRÍCULA": "200000001", "MATRICULA": "", "NOME": "Ana"},
            {"MATRÍCULA": "", "MATRICULA": "200000002", "NOME": "Bruno"},
        ]
    )
    mapped = ColumnMapper({"MATRICULA": ["MATRÍCULA", "MATRICULA"]}).map_dataframe(df)
    assert list(mapped.columns).count("MATRICULA") == 1
    assert list(mapped["MATRICULA"]) == ["200000001", "200000002"]


def test_unify_cp1252_semicolon_leading_zeros_case_insensitive_regex_and_presets(tmp_path: Path) -> None:
    f1 = tmp_path / "e1.csv"
    f1.write_bytes(
        "matrícula;nome;email\n000123456;João Teste;joao@exemplo.local\n123456789abc;Maria Ruim;invalido\n".encode(
            "cp1252"
        )
    )
    f2 = tmp_path / "e2.csv"
    f2.write_text(
        "matricula,nome,email\n200000001,Ana Duplicada,ana@exemplo.local\n200000001,Ana Duplicada,ana@exemplo.local\n",
        encoding="utf-8-sig",
    )

    opts = UnificationOptions(
        column_mapping={"MATRICULA": ("MATRÍCULA", "MATRICULA")},
        validations=(
            ValidationRuleSpec(column="matricula", regex=r"\d{9}", error_message="Deve ter 9 digitos."),
            ValidationRuleSpec(column="email", preset="email_valido"),
        ),
        deduplication_mode="manter_primeiro",
        deduplication_keys=("matricula",),
        output_format="ambos",
    )
    res = UnificationEngine().unify_directory(tmp_path, options=opts)
    assert len(res.valid_df) == 2
    assert set(res.valid_df["MATRICULA"]) == {"000123456", "200000001"}
    assert len(res.invalid_df) == 1
    assert "MOTIVO_FALHA" in res.invalid_df.columns
    assert "MATRICULA" in res.invalid_df.iloc[0]["MOTIVO_FALHA"]
    assert len(res.duplicates_df) == 1

    written = export_unification_result(res, tmp_path / "out", output_format="ambos")
    xlsx_path = next(p for p in written if p.suffix == ".xlsx")
    wb = openpyxl.load_workbook(xlsx_path)
    assert "Resumo" in wb.sheetnames
    assert "Base_Consolidada_Valida" in wb.sheetnames
    assert "Inconformidades_Regras" in wb.sheetnames
    assert "Duplicados_Removidos" in wb.sheetnames
    assert "Auditoria_Arquivos" in wb.sheetnames


def test_read_error_policy_interrupt_vs_continue(tmp_path: Path) -> None:
    good = tmp_path / "good.csv"
    good.write_text("NOME,MATRICULA\nAna,200000001\n", encoding="utf-8")
    bad = tmp_path / "bad.xlsx"
    bad.write_bytes(b"not a valid xlsx file")

    with pytest.raises(RuntimeError, match="bad.xlsx"):
        UnificationEngine().unify_directory(
            tmp_path, options=UnificationOptions(read_error_policy="interromper")
        )

    res = UnificationEngine().unify_directory(
        tmp_path, options=UnificationOptions(read_error_policy="registrar_e_continuar")
    )
    assert res.stats["arquivos_ok"] == 1
    assert res.stats["arquivos_erro"] == 1
    assert len(res.valid_df) == 1


def test_invalid_regex_raises_friendly_error_and_cli_legacy_config(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="Expressao regular invalida"):
        RegexFullMatchValidator("[nao_fecha")

    data_dir = tmp_path / "in"
    data_dir.mkdir()
    (data_dir / "a.csv").write_text("MATRICULA,NOME\n200000001,Teste\n", encoding="utf-8")
    cfg = {
        "input_dir": str(data_dir),
        "output_dir": "out",
        "output_format": "xlsx",
        "validations": [{"column": "matricula", "preset": "matricula_unb_9d"}],
    }
    opts = options_from_config(cfg)
    assert len(opts.validations) == 1

    assert cli_main(["--input-dir", str(data_dir), "--output-dir", "saida"]) == 0
    assert (data_dir / "saida" / "Base_Consolidada_Valida.xlsx").exists()
    assert cli_main(["--input-dir", str(tmp_path / "inexistente")]) == 1


def test_all_presets_validate_expected_values() -> None:
    df = pd.DataFrame(
        [
            {"CPF": "90000000001", "OBRIG": "ok", "VALOR": "10,5"},
            {"CPF": "123", "OBRIG": "   ", "VALOR": "-2"},
        ]
    )
    opts = UnificationOptions(
        validations=(
            ValidationRuleSpec(column="CPF", preset="cpf_11d"),
            ValidationRuleSpec(column="OBRIG", preset="nao_vazio"),
            ValidationRuleSpec(column="VALOR", preset="numerico_positivo"),
        )
    )
    from support_utils.unifier.validators import apply_validations

    valid, invalid, warnings = apply_validations(df, opts.validations)
    assert warnings == []
    assert len(valid) == 1
    assert len(invalid) == 1


def test_validator_presets_allowed_values_and_error_cases() -> None:
    import pandas as pd
    import pytest

    from support_utils.unifier.validators import (
        AllowedValuesValidator,
        PresetValidator,
        ValidatorRegistry,
        get_preset_labels,
    )

    assert "matricula_unb_9d" in get_preset_labels()

    v_pos = PresetValidator("numerico_positivo")
    assert list(v_pos.validate(pd.Series(["10,5", "1.234,5", "0", "", "abc"]))) == [
        True,
        True,
        False,
        False,
        False,
    ]
    v_ne = PresetValidator("nao_vazio")
    assert list(v_ne.validate(pd.Series(["ok", "   "]))) == [True, False]

    v_allow_cs = AllowedValuesValidator(["OK", "NO"], case_sensitive=True)
    assert list(v_allow_cs.validate(pd.Series(["OK", "ok"]))) == [True, False]
    v_allow_ci = AllowedValuesValidator(["OK", "NO"], case_sensitive=False)
    assert list(v_allow_ci.validate(pd.Series(["OK", "ok"]))) == [True, True]

    with pytest.raises(ValueError, match="Expressao regular invalida"):
        RegexFullMatchValidator("[invalid")
    with pytest.raises(ValueError, match="desconhecido"):
        PresetValidator("nao_existe")

    reg = ValidatorRegistry()
    with pytest.raises(ValueError, match="nao encontrado"):
        reg.build(ValidationRuleSpec(column="A", preset="x"))
    with pytest.raises(ValueError, match="incompleta"):
        reg.build(ValidationRuleSpec(column="A"))
