"""Validadores declarativos de colunas plugaveis (Strategy + Registry OCP)."""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Protocol

import pandas as pd

from support_utils.core.text import normalize_col_label, parse_float, strip_trailing_dot_zero

from .models import ValidationRuleSpec


class FieldValidator(Protocol):
    """Contrato minimo para qualquer validador de coluna (Regex, Preset, Pandera, Pydantic etc.)."""

    def validate(self, series: pd.Series) -> pd.Series: ...


class RegexFullMatchValidator:
    """Valida usando re.fullmatch (previne falsos positivos quando usuario esquece '$')."""

    def __init__(self, pattern: str) -> None:
        try:
            self._compiled = re.compile(pattern)
        except re.error as exc:
            raise ValueError(f"Expressao regular invalida '{pattern}': {exc}") from exc

    def validate(self, series: pd.Series) -> pd.Series:
        return series.apply(lambda v: bool(self._compiled.fullmatch(v)))


class AllowedValuesValidator:
    """Valida se cada celula pertence a um conjunto fechado de valores permitidos."""

    def __init__(self, allowed_values: Sequence[str], case_sensitive: bool = False) -> None:
        self._case_sensitive = case_sensitive
        if case_sensitive:
            self._allowed = {str(v).strip() for v in allowed_values}
        else:
            self._allowed = {str(v).strip().upper() for v in allowed_values}

    def validate(self, series: pd.Series) -> pd.Series:
        if self._case_sensitive:
            return series.apply(lambda v: v.strip() in self._allowed)
        return series.apply(lambda v: v.strip().upper() in self._allowed)


class _NumericPositiveValidator:
    def validate(self, series: pd.Series) -> pd.Series:
        def _ok(val: str) -> bool:
            s = val.strip()
            if not s:
                return False
            try:
                num_str = (
                    s.replace(".", "").replace(",", ".") if ("," in s and "." in s) else s.replace(",", ".")
                )
                float(num_str)
            except ValueError:
                return False
            return parse_float(s) > 0

        return series.apply(_ok)


class _NonEmptyValidator:
    def validate(self, series: pd.Series) -> pd.Series:
        return series.str.strip() != ""


PRESET_DEFINITIONS: dict[str, tuple[str, str, FieldValidator]] = {
    "matricula_unb_9d": (
        "Matricula UnB (9 digitos numericos)",
        "A matricula nao segue o padrao de 9 digitos numericos.",
        RegexFullMatchValidator(r"\d{9}"),
    ),
    "cpf_11d": (
        "CPF (11 digitos numericos)",
        "O CPF deve conter exatamente 11 digitos numericos.",
        RegexFullMatchValidator(r"\d{11}"),
    ),
    "email_valido": (
        "E-mail valido",
        "O endereco de e-mail esta em formato invalido.",
        RegexFullMatchValidator(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}"),
    ),
    "nao_vazio": (
        "Campo obrigatorio (nao vazio)",
        "O campo esta vazio.",
        _NonEmptyValidator(),
    ),
    "numerico_positivo": (
        "Numero positivo (> 0)",
        "O valor deve ser um numero maior que zero.",
        _NumericPositiveValidator(),
    ),
}


def get_preset_labels() -> dict[str, str]:
    """Retorna mapa {id_preset: rotulo_amigavel} para uso em interfaces graficas."""
    return {key: info[0] for key, info in PRESET_DEFINITIONS.items()}


class PresetValidator:
    """Adaptador que resolve presets prontos pelo identificador."""

    def __init__(self, preset_name: str) -> None:
        key = preset_name.strip().lower()
        if key not in PRESET_DEFINITIONS:
            available = ", ".join(sorted(PRESET_DEFINITIONS))
            raise ValueError(f"Preset de validacao desconhecido: '{preset_name}'. Opcoes: {available}.")
        self.label, self.default_error_message, self._inner = PRESET_DEFINITIONS[key]

    def validate(self, series: pd.Series) -> pd.Series:
        return self._inner.validate(series)


class ValidatorRegistry:
    """Fabrica/registro extensivel que constroi validadores a partir de ValidationRuleSpec."""

    def __init__(self) -> None:
        self._presets: dict[str, tuple[str, str, FieldValidator]] = {}

    def register_preset(
        self, key: str, label: str, default_error_message: str, validator: FieldValidator
    ) -> ValidatorRegistry:
        self._presets[key.strip().lower()] = (label, default_error_message, validator)
        return self

    def build(self, rule: ValidationRuleSpec) -> tuple[FieldValidator, str]:
        if rule.preset:
            key = rule.preset.strip().lower()
            entry = self._presets.get(key)
            if entry is None:
                available = ", ".join(sorted(self._presets))
                raise ValueError(f"Preset de validacao '{rule.preset}' nao encontrado. Opcoes: {available}.")
            _, default_msg, validator = entry
            msg = (
                rule.error_message if rule.error_message != "Valor fora do padrao esperado." else default_msg
            )
            return validator, msg
        if rule.allowed_values:
            return AllowedValuesValidator(rule.allowed_values), rule.error_message
        if rule.regex:
            return RegexFullMatchValidator(rule.regex), rule.error_message
        raise ValueError("Regra de validacao incompleta: informe 'preset', 'regex' ou 'allowed_values'.")


def create_default_validator_registry() -> ValidatorRegistry:
    """Cria registro padrao contendo todos os presets prontos."""
    registry = ValidatorRegistry()
    for key, (label, msg, val) in PRESET_DEFINITIONS.items():
        registry.register_preset(key, label, msg, val)
    return registry


def resolve_target_columns(df: pd.DataFrame, rule: ValidationRuleSpec) -> list[str]:
    """Localiza colunas-alvo de forma case-insensitive e sem depender de acentuacao."""
    norm_to_actual = {normalize_col_label(col): str(col) for col in df.columns}
    if rule.column:
        norm_target = normalize_col_label(rule.column)
        actual = norm_to_actual.get(norm_target)
        return [actual] if actual is not None else []
    if rule.column_keywords:
        norm_kws = [normalize_col_label(kw) for kw in rule.column_keywords if normalize_col_label(kw)]
        return [str(col) for col in df.columns if any(kw in normalize_col_label(col) for kw in norm_kws)]
    return []


def apply_validations(
    df: pd.DataFrame,
    rules: Sequence[ValidationRuleSpec],
    registry: ValidatorRegistry | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, list[str]]:
    """Aplica todas as regras de validacao e separa (validos, invalidos, avisos)."""
    if not rules or df.empty:
        return df.copy(), pd.DataFrame(), []

    reg = registry or create_default_validator_registry()
    working = df.copy()
    warnings: list[str] = []
    failure_reasons = pd.Series("", index=working.index, dtype=str)
    invalid_mask = pd.Series(False, index=working.index, dtype=bool)

    for rule in rules:
        validator, error_msg = reg.build(rule)
        target_cols = resolve_target_columns(working, rule)
        if not target_cols:
            warnings.append(
                f"Nenhuma coluna encontrada para a regra (column='{rule.column}', keywords={rule.column_keywords})."
            )
            continue
        for col in target_cols:
            cleaned = working[col].apply(strip_trailing_dot_zero)
            working[col] = cleaned
            ok_mask = validator.validate(cleaned).astype(bool)
            cur_invalid = ~ok_mask
            invalid_mask = invalid_mask | cur_invalid
            failure_reasons = failure_reasons.where(~cur_invalid, failure_reasons + f"[{col}: {error_msg}] ")

    if invalid_mask.any():
        df_invalid = working[invalid_mask].copy()
        df_invalid["MOTIVO_FALHA"] = failure_reasons[invalid_mask].str.strip()
        df_valid = working[~invalid_mask].copy()
        return df_valid, df_invalid, warnings

    return working, pd.DataFrame(), warnings
