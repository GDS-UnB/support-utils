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


def test_hybrid_aligner_abbreviations_veto_and_content_promotion(tmp_path: Path) -> None:
    import json

    from support_utils.unifier import (
        HybridSchemaAligner,
        build_unique_file_labels,
        extract_column_profile,
        hungarian_max_assignment,
        lexical_header_similarity,
        load_aliases_from_json,
    )

    # 1. Abreviação por truncamento + perfil compativel (Mat. == Matricula 9d)
    df_a = pd.DataFrame(
        {"Matrícula": ["211034567", "221098765"], "Data de Nascimento": ["01/02/2000", "03/04/2001"]}
    )
    df_b = pd.DataFrame({"Mat.": ["201011122", "231044455"], "Dt. Nasc.": ["05/06/2002", "07/08/1999"]})
    plan_ok = suggest_positional_union(
        {"a.csv": list(df_a.columns), "b.csv": list(df_b.columns)},
        samples_by_file={"a.csv": df_a, "b.csv": df_b},
    )
    assert plan_ok.final_columns == ("MATRICULA", "DATA DE NASCIMENTO")
    assert plan_ok.file_bindings["b.csv"] == ("Mat.", "Dt. Nasc.")

    # 2. Veto por incompatibilidade de conteudo (Mat. = texto de disciplina != Matricula 9d)
    df_c = pd.DataFrame({"Mat.": ["Calculo 1", "GDS", "Estruturas"]})
    plan_veto = suggest_positional_union(
        {"a.csv": ["Matrícula"], "c.csv": ["Mat."]},
        samples_by_file={"a.csv": df_a[["Matrícula"]], "c.csv": df_c},
    )
    assert len(plan_veto.final_columns) == 2

    # 3. Contracao consonantal + prefixo (Qtd. Quiz <-> Quantidade de Quizzes)
    assert lexical_header_similarity("Qtd. Quiz", "Quantidade de Quizzes") >= 0.80

    # 4. Promocao por overlap real de valores (RA <-> Matricula)
    df_ra = pd.DataFrame({"RA": ["200000001", "200000002", "200000003"]})
    df_mat = pd.DataFrame({"Matrícula": ["200000001", "200000002", "200000004"]})
    plan_overlap = suggest_positional_union(
        {"r.csv": ["RA"], "m.csv": ["Matrícula"]},
        samples_by_file={"r.csv": df_ra, "m.csv": df_mat},
    )
    assert len(plan_overlap.final_columns) == 1

    # 5. Promocao estrutural por tipo unico (Contato <-> E-mail)
    df_em1 = pd.DataFrame({"E-mail": ["ana@exemplo.local", "bruno@exemplo.local"]})
    df_em2 = pd.DataFrame({"Contato": ["carla@exemplo.local", "davi@exemplo.local"]})
    plan_email = suggest_positional_union(
        {"e1.csv": ["E-mail"], "e2.csv": ["Contato"]},
        samples_by_file={"e1.csv": df_em1, "e2.csv": df_em2},
    )
    assert len(plan_email.final_columns) == 1

    # 6. Protecao contra falsos positivos: Nota P1 vs Nota P2 e Nome do Aluno vs Nome do Professor
    assert lexical_header_similarity("Nota P1", "Nota P2") <= 0.35
    assert lexical_header_similarity("Nome do Aluno", "Nome do Professor") <= 0.50

    # 7. Alocacao global 1-para-1 (Hungaro)
    pairs = hungarian_max_assignment([[0.9, 0.2], [0.85, 0.8]])
    assert sorted(pairs) == [(0, 0), (1, 1)]
    assert hungarian_max_assignment([]) == []

    # 8. Aliases externos declarativos via JSON
    alias_file = tmp_path / "aliases.json"
    alias_file.write_text(json.dumps({"IDENTIFICADOR": ["cod_interno", "id_legado"]}), encoding="utf-8")
    alias_map = load_aliases_from_json(alias_file)
    aligner = HybridSchemaAligner(alias_map=alias_map)
    plan_alias = aligner.align({"f1.csv": ["cod_interno"], "f2.csv": ["id_legado"]})
    assert plan_alias.final_columns == ("IDENTIFICADOR",)

    # 9. Perfil vazio e homonimos
    empty_prof = extract_column_profile(pd.Series(["", None]))
    assert empty_prof.sample_count == 0
    dir_a = tmp_path / "pasta_a"
    dir_b = tmp_path / "pasta_b"
    dir_a.mkdir()
    dir_b.mkdir()
    fa = dir_a / "dados.csv"
    fb = dir_b / "dados.csv"
    fa.write_text("NOME,MATRICULA\nAna,200000001\n", encoding="utf-8-sig")
    fb.write_text("NOME,MATRICULA\nBruno,200000002\n", encoding="utf-8-sig")
    labels = build_unique_file_labels([fa, fb])
    assert labels[fa] != labels[fb]
    res = UnificationEngine().unify_files([fa, fb])
    assert len(res.valid_df) == 2
    assert set(res.valid_df["ORIGEM"]) == {labels[fa], labels[fb]}
