"""Regras genéricas de reconciliação multi-sinal R0–R9 (Strategy + Chain + Registry OCP)."""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Protocol

from .models import (
    CandidateRecord,
    InactiveRecordMatch,
    MatchContext,
    MatchEvaluation,
    TargetRecord,
)
from .normalizers import (
    GENERIC_SURNAMES,
    StringSimilarityBackend,
    email_contains_identifier,
    extract_long_digit_sequences,
    get_default_similarity_backend,
    identifier_distance,
    is_institutional_domain,
    names_compatible_no_conflict,
    token_matches,
)


class MatchRule(Protocol):
    """Contrato mínimo (ISP) para qualquer regra de reconciliação plugável (OCP)."""

    name: str
    priority: int
    allow_reference_collision: bool

    def evaluate(
        self, target: TargetRecord, candidate: CandidateRecord, ctx: MatchContext
    ) -> MatchEvaluation | None: ...


def _split_full_and_short(
    target: TargetRecord, candidate: CandidateRecord
) -> tuple[TargetRecord | CandidateRecord, TargetRecord | CandidateRecord]:
    """Define qual lado possui o nome mais completo e qual possui a forma abreviada/parcial."""
    if len(target.tokens) >= len(candidate.tokens):
        return target, candidate
    return candidate, target


def _combined_email_alpha(target: TargetRecord, candidate: CandidateRecord) -> str:
    return f"{target.email_alpha}|{candidate.email_alpha}"


def _unverified_divergent_id(target: TargetRecord, candidate: CandidateRecord, ctx: MatchContext) -> bool:
    """Proteção opcional quando não há base de referência oficial configurada."""
    if ctx.reference_index.enabled or not ctx.options.bloquear_id_divergente_sem_referencia:
        return False
    expected = ctx.options.tamanho_id_esperado
    dist = identifier_distance(target.identifier, candidate.identifier, expected)
    return bool(
        len(candidate.identifier) == expected and (dist is None or dist > ctx.options.distancia_maxima_id)
    )


class ExactEmailRule:
    """R0: E-mail normalizado idêntico entre base principal e candidata."""

    name = "R0_EMAIL_EXATO"
    priority = 5
    allow_reference_collision = True

    def evaluate(
        self, target: TargetRecord, candidate: CandidateRecord, ctx: MatchContext
    ) -> MatchEvaluation | None:
        if not target.email_low or not candidate.email_low or target.email_low != candidate.email_low:
            return None
        if ctx.reference_index.belongs_to_other_reference(target.identifier, candidate.identifier):
            other_name = ctx.reference_index.other_owner_name(candidate.identifier)
            return MatchEvaluation(
                rule="R0_EMAIL_EXATO_COM_COLISAO",
                confidence=89.0,
                tier="REVISAO",
                situacao="REVISAO_MANUAL",
                explanation=(
                    f"O e-mail '{candidate.email}' é idêntico nos dois arquivos, mas o identificador "
                    f"na base candidata ({candidate.identifier}) pertence a outro registro oficial ({other_name})."
                ),
            )
        same_id = bool(target.identifier and target.identifier == candidate.identifier)
        return MatchEvaluation(
            rule=self.name,
            confidence=99.5,
            tier="ALTA",
            situacao="IDENTIFICADOR_JA_CORRETO" if same_id else "IDENTIFICADOR_DIVERGENTE_RECUPERADO",
            explanation=f"E-mail idêntico encontrado nas duas bases ({candidate.email}).",
        )


class ExactIdentifierRule:
    """R1: Identificador principal e candidato coincidem exatamente."""

    name = "R1_IDENTIFICADOR_EXATO"
    priority = 10
    allow_reference_collision = True

    def evaluate(
        self, target: TargetRecord, candidate: CandidateRecord, ctx: MatchContext
    ) -> MatchEvaluation | None:
        if not target.identifier or not candidate.identifier or candidate.identifier != target.identifier:
            return None
        name_note = ""
        if candidate.tokens and target.tokens and candidate.tokens != target.tokens:
            name_note = f" (Atenção: nome na base candidata é '{candidate.name}'.)"
        return MatchEvaluation(
            rule=self.name,
            confidence=100.0,
            tier="ALTA",
            situacao="IDENTIFICADOR_JA_CORRETO",
            explanation=(
                "O identificador na base candidata já coincide exatamente com o da base principal."
                + name_note
            ),
        )


class IdentifierInEmailRule:
    """R2: Identificador de um registro aparece isolado dentro do e-mail do outro."""

    name = "R2_IDENTIFICADOR_NO_EMAIL"
    priority = 20
    allow_reference_collision = True

    def evaluate(
        self, target: TargetRecord, candidate: CandidateRecord, ctx: MatchContext
    ) -> MatchEvaluation | None:
        found_target_in_cand = email_contains_identifier(candidate.email_low, target.identifier)
        found_cand_in_target = email_contains_identifier(target.email_low, candidate.identifier)
        if not (found_target_in_cand or found_cand_in_target):
            return None

        if ctx.reference_index.belongs_to_other_reference(target.identifier, candidate.identifier):
            other_name = ctx.reference_index.other_owner_name(candidate.identifier)
            return MatchEvaluation(
                rule="R2_IDENTIFICADOR_NO_EMAIL_COM_COLISAO",
                confidence=89.0,
                tier="REVISAO",
                situacao="REVISAO_MANUAL",
                explanation=(
                    f"O identificador oficial ({target.identifier}) aparece no e-mail '{candidate.email}', "
                    f"mas o ID preenchido na base candidata ({candidate.identifier}) pertence a outro titular ({other_name})."
                ),
            )

        if found_target_in_cand:
            msg = f"O identificador ({target.identifier}) aparece diretamente no e-mail '{candidate.email}'."
        else:
            msg = f"O identificador candidato ({candidate.identifier}) aparece no e-mail '{target.email}'."
        return MatchEvaluation(
            rule=self.name,
            confidence=99.0,
            tier="ALTA",
            situacao="IDENTIFICADOR_DIVERGENTE_RECUPERADO",
            explanation=msg,
        )


class ExactFullNameRule:
    """R3: Nome normalizado idêntico (>= 2 palavras) com checagem de homônimos na referência."""

    name = "R3_NOME_COMPLETO_EXATO"
    priority = 30
    allow_reference_collision = False

    def evaluate(
        self, target: TargetRecord, candidate: CandidateRecord, ctx: MatchContext
    ) -> MatchEvaluation | None:
        if len(target.tokens) < 2 or target.tokens != candidate.tokens:
            return None
        if ctx.reference_index.has_homonym(target.tokens):
            return MatchEvaluation(
                rule="R3_NOME_EXATO_COM_HOMONIMO",
                confidence=86.0,
                tier="REVISAO",
                situacao="REVISAO_MANUAL",
                explanation=(
                    "Nome completo idêntico, porém existem homônimos com o mesmo nome "
                    "na base de referência oficial."
                ),
            )
        return MatchEvaluation(
            rule=self.name,
            confidence=97.0,
            tier="ALTA",
            situacao="IDENTIFICADOR_DIVERGENTE_RECUPERADO",
            explanation="Nome completo normalizado idêntico sem conflito na base de referência.",
        )


class NearIdentifierRule:
    """R4: Erro de 1 a N dígitos/transposição no identificador confirmado por nome ou e-mail."""

    name = "R4_IDENTIFICADOR_PROXIMO_COM_NOME_OU_EMAIL"
    priority = 40
    allow_reference_collision = False

    def evaluate(
        self, target: TargetRecord, candidate: CandidateRecord, ctx: MatchContext
    ) -> MatchEvaluation | None:
        dist = identifier_distance(target.identifier, candidate.identifier, ctx.options.tamanho_id_esperado)
        if dist is None or not (1 <= dist <= ctx.options.distancia_maxima_id):
            return None
        if not target.tokens or not candidate.tokens:
            return None

        full_rec, short_rec = _split_full_and_short(target, candidate)
        if not token_matches(full_rec.first_token, short_rec.first_token, 85):
            return None
        is_compat, _ = names_compatible_no_conflict(full_rec.tokens, short_rec.tokens)
        if not is_compat:
            return None

        email_alpha = _combined_email_alpha(target, candidate)
        surname_in_name = any(
            any(token_matches(s, m, 85) for m in short_rec.surnames) for s in full_rec.surnames
        )
        surname_in_email = any(len(s) >= 4 and s.lower() in email_alpha for s in full_rec.surnames)
        if not (surname_in_name or surname_in_email):
            return None

        onde = "nome" if surname_in_name else "e-mail"
        return MatchEvaluation(
            rule=self.name,
            confidence=95.0 if dist == 1 else 94.0,
            tier="ALTA",
            situacao="IDENTIFICADOR_DIVERGENTE_RECUPERADO",
            explanation=(
                f"Identificador ({candidate.identifier}) difere por {dist} dígito(s)/inversão "
                f"de ({target.identifier}), com primeiro nome e sobrenome confirmados no {onde}."
            ),
        )


class PartialNameEmailCorroboratedRule:
    """R5: Nome parcial compatível sem conflito corroborado por sobrenomes no e-mail."""

    name = "R5_NOME_PARCIAL_CORROBORADO_PELO_EMAIL"
    priority = 50
    allow_reference_collision = False

    def _eval_multi_surname(
        self,
        full_rec: TargetRecord | CandidateRecord,
        surnames_in_name: set[str],
        surnames_in_email: set[str],
    ) -> MatchEvaluation | None:
        covered_surnames = surnames_in_name | surnames_in_email
        new_from_email = surnames_in_email - surnames_in_name
        has_distinctive_new = any(s not in GENERIC_SURNAMES for s in new_from_email)
        enough_coverage = (
            has_distinctive_new or len(new_from_email) >= 2 or covered_surnames == set(full_rec.surnames)
        )
        if len(covered_surnames) >= 2 and len(new_from_email) >= 1 and enough_coverage:
            return MatchEvaluation(
                rule=self.name,
                confidence=93.0,
                tier="ALTA",
                situacao="IDENTIFICADOR_DIVERGENTE_RECUPERADO",
                explanation=(
                    f"Primeiro nome compatível sem conflito e {len(covered_surnames)} sobrenomes "
                    f"confirmados entre nome e e-mail ({', '.join(sorted(covered_surnames))})."
                ),
            )
        return None

    @staticmethod
    def _eval_institutional_email(
        target: TargetRecord,
        candidate: CandidateRecord,
        full_rec: TargetRecord | CandidateRecord,
        surnames_in_email: set[str],
        ctx: MatchContext,
    ) -> MatchEvaluation | None:
        if not surnames_in_email:
            return None
        inst_domains = ctx.options.dominios_institucionais
        inst_email = (
            candidate.email
            if is_institutional_domain(candidate.email_domain, inst_domains)
            else (target.email if is_institutional_domain(target.email_domain, inst_domains) else "")
        )
        if not inst_email:
            return None
        unique_pair = any(
            ctx.reference_index.is_unique_first_surname(full_rec.first_token, s)
            if ctx.reference_index.enabled
            else s not in GENERIC_SURNAMES
            for s in surnames_in_email
        )
        if not unique_pair:
            return None
        return MatchEvaluation(
            rule="R5_NOME_PARCIAL_EMAIL_INSTITUCIONAL",
            confidence=92.0,
            tier="ALTA",
            situacao="IDENTIFICADOR_DIVERGENTE_RECUPERADO",
            explanation=(
                f"Primeiro nome compatível com e-mail institucional ({inst_email}) contendo "
                f"sobrenome único ({', '.join(sorted(surnames_in_email))})."
            ),
        )

    def evaluate(
        self, target: TargetRecord, candidate: CandidateRecord, ctx: MatchContext
    ) -> MatchEvaluation | None:
        if _unverified_divergent_id(target, candidate, ctx) or not target.tokens or not candidate.tokens:
            return None

        full_rec, short_rec = _split_full_and_short(target, candidate)
        if not token_matches(full_rec.first_token, short_rec.first_token, 85):
            return None
        is_compat, _ = names_compatible_no_conflict(full_rec.tokens, short_rec.tokens)
        if not is_compat:
            return None

        email_alpha = _combined_email_alpha(target, candidate)
        surnames_in_name = {
            s for s in full_rec.surnames if any(token_matches(s, m, 85) for m in short_rec.surnames)
        }
        surnames_in_email = {s for s in full_rec.surnames if len(s) >= 4 and s.lower() in email_alpha}

        multi = self._eval_multi_surname(full_rec, surnames_in_name, surnames_in_email)
        if multi is not None:
            return multi
        return self._eval_institutional_email(target, candidate, full_rec, surnames_in_email, ctx)


class StrongPartialNameRule:
    """R6: Nome parcial longo (>= 3 tokens distintos) compatível e sem sobrenomes conflitantes."""

    name = "R6_NOME_PARCIAL_FORTE_SEM_CONFLITO"
    priority = 60
    allow_reference_collision = False

    def evaluate(
        self, target: TargetRecord, candidate: CandidateRecord, ctx: MatchContext
    ) -> MatchEvaluation | None:
        if _unverified_divergent_id(target, candidate, ctx):
            return None
        full_rec, short_rec = _split_full_and_short(target, candidate)
        if len(short_rec.tokens) < 3 or not token_matches(full_rec.first_token, short_rec.first_token, 85):
            return None
        is_compat, matched_full = names_compatible_no_conflict(full_rec.tokens, short_rec.tokens)
        if not is_compat or len(set(matched_full)) < 3:
            return None
        return MatchEvaluation(
            rule=self.name,
            confidence=88.0,
            tier="REVISAO",
            situacao="REVISAO_MANUAL",
            explanation=(
                f"Nome '{short_rec.name}' possui {len(set(matched_full))} palavras coincidentes "
                f"com '{full_rec.name}', sem sobrenomes conflitantes."
            ),
        )


class SingleDigitFirstNameRule:
    """R7: Identificador diferindo por apenas 1 dígito + primeiro nome compatível."""

    name = "R7_IDENTIFICADOR_1_DIGITO_COM_PRIMEIRO_NOME"
    priority = 70
    allow_reference_collision = False

    def evaluate(
        self, target: TargetRecord, candidate: CandidateRecord, ctx: MatchContext
    ) -> MatchEvaluation | None:
        if identifier_distance(target.identifier, candidate.identifier, ctx.options.tamanho_id_esperado) != 1:
            return None
        if not target.tokens or not candidate.tokens:
            return None
        full_rec, short_rec = _split_full_and_short(target, candidate)
        if not token_matches(full_rec.first_token, short_rec.first_token, 85):
            return None
        is_compat, _ = names_compatible_no_conflict(full_rec.tokens, short_rec.tokens)
        if not is_compat:
            return None
        return MatchEvaluation(
            rule=self.name,
            confidence=85.0,
            tier="REVISAO",
            situacao="REVISAO_MANUAL",
            explanation=(
                f"Identificador ({candidate.identifier}) difere por apenas 1 dígito de "
                f"({target.identifier}) e o primeiro nome confere."
            ),
        )


class ControlledFuzzyNameRule:
    """R8: Similaridade global token_sort_ratio controlada por primeiro nome e metade dos sobrenomes."""

    name = "R8_FUZZY_NOME_COMPLETO"
    priority = 80
    allow_reference_collision = False

    def __init__(self, backend: StringSimilarityBackend | None = None) -> None:
        self._backend = backend

    def evaluate(
        self, target: TargetRecord, candidate: CandidateRecord, ctx: MatchContext
    ) -> MatchEvaluation | None:
        if _unverified_divergent_id(target, candidate, ctx):
            return None
        if len(candidate.tokens) < 2 or len(target.tokens) < 2:
            return None
        sim = self._backend or get_default_similarity_backend()
        tso = sim.token_sort_ratio(target.norm_name, candidate.norm_name)
        if tso < ctx.options.limiar_fuzzy_revisao_manual:
            return None
        if sim.ratio(target.first_token, candidate.first_token) < 78:
            return None
        full_rec, short_rec = _split_full_and_short(target, candidate)
        matched_surnames = sum(
            1 for m in short_rec.surnames if any(sim.ratio(m, s) >= 82 for s in full_rec.surnames)
        )
        needed = max(1, math.ceil(len(short_rec.surnames) / 2))
        if matched_surnames < needed:
            return None
        return MatchEvaluation(
            rule=self.name,
            confidence=round(tso, 1),
            tier="REVISAO",
            situacao="REVISAO_MANUAL",
            explanation=(
                f"Alta similaridade textual ({tso:.1f}%) entre '{candidate.name}' e '{target.name}', "
                "sugerindo variação ortográfica ou omissão de parte do nome."
            ),
        )


class PartialNameDistinctiveEmailRule:
    """R9: Primeiro nome compatível + sobrenome não genérico inédito presente no e-mail."""

    name = "R9_NOME_PARCIAL_COM_SOBRENOME_NO_EMAIL"
    priority = 90
    allow_reference_collision = False

    def evaluate(
        self, target: TargetRecord, candidate: CandidateRecord, ctx: MatchContext
    ) -> MatchEvaluation | None:
        if _unverified_divergent_id(target, candidate, ctx):
            return None
        if not target.tokens or not candidate.tokens:
            return None
        full_rec, short_rec = _split_full_and_short(target, candidate)
        if not token_matches(full_rec.first_token, short_rec.first_token, 85):
            return None
        is_compat, _ = names_compatible_no_conflict(full_rec.tokens, short_rec.tokens)
        if not is_compat:
            return None

        email_alpha = _combined_email_alpha(target, candidate)
        surnames_in_name = {
            s for s in full_rec.surnames if any(token_matches(s, m, 85) for m in short_rec.surnames)
        }
        distinctive_in_email = [
            s
            for s in full_rec.surnames
            if s not in surnames_in_name
            and len(s) >= 4
            and s not in GENERIC_SURNAMES
            and s.lower() in email_alpha
        ]
        if not distinctive_in_email:
            return None
        return MatchEvaluation(
            rule=self.name,
            confidence=80.0,
            tier="REVISAO",
            situacao="REVISAO_MANUAL",
            explanation=(
                f"Primeiro nome compatível e sobrenome não genérico ({', '.join(distinctive_in_email)}) "
                "presente no e-mail cadastrado."
            ),
        )


class RulePipeline:
    """Cadeia de responsabilidade ordenada por prioridade com guarda anti-colisão centralizada."""

    def __init__(self, rules: Sequence[MatchRule]) -> None:
        self._rules: tuple[MatchRule, ...] = tuple(sorted(rules, key=lambda r: r.priority))

    @property
    def rules(self) -> tuple[MatchRule, ...]:
        return self._rules

    def evaluate(
        self, target: TargetRecord, candidate: CandidateRecord, ctx: MatchContext
    ) -> MatchEvaluation | None:
        belongs_to_other = ctx.reference_index.belongs_to_other_reference(
            target.identifier, candidate.identifier
        )
        for rule in self._rules:
            if belongs_to_other and not rule.allow_reference_collision:
                continue
            ev = rule.evaluate(target, candidate, ctx)
            if ev is not None:
                return ev
        return None


class RuleRegistry:
    """Registro extensível de regras (OCP): permite adicionar regras sem editar o motor."""

    def __init__(self) -> None:
        self._rules: list[MatchRule] = []

    def register(self, rule: MatchRule) -> RuleRegistry:
        self._rules.append(rule)
        return self

    def build_pipeline(self) -> RulePipeline:
        return RulePipeline(self._rules)


def create_default_registry() -> RuleRegistry:
    """Cria o registro padrão contendo as 10 regras R0–R9 na ordem canônica."""
    registry = RuleRegistry()
    for rule in (
        ExactEmailRule(),
        ExactIdentifierRule(),
        IdentifierInEmailRule(),
        ExactFullNameRule(),
        NearIdentifierRule(),
        PartialNameEmailCorroboratedRule(),
        StrongPartialNameRule(),
        SingleDigitFirstNameRule(),
        ControlledFuzzyNameRule(),
        PartialNameDistinctiveEmailRule(),
    ):
        registry.register(rule)
    return registry


class InactiveRecordMatcher(Protocol):
    """Contrato (ISP/DIP) para localizar registros inativos quando não há match ativo."""

    def find_match(
        self, target: TargetRecord, inactive_records: Sequence[CandidateRecord]
    ) -> InactiveRecordMatch | None: ...


class DefaultInactiveRecordMatcher:
    """Busca indexada em O(1) nos inativos: ID exato -> e-mail exato -> ID no e-mail -> nome exato."""

    def __init__(self) -> None:
        self._cached_list_id: int | None = None
        self._cached_len: int = -1
        self._by_id: dict[str, CandidateRecord] = {}
        self._by_email: dict[str, CandidateRecord] = {}
        self._by_email_digits: dict[str, CandidateRecord] = {}
        self._by_tokens: dict[tuple[str, ...], CandidateRecord] = {}

    def _ensure_index(self, inactive_records: Sequence[CandidateRecord]) -> None:
        cur_id = id(inactive_records)
        cur_len = len(inactive_records)
        if self._cached_list_id == cur_id and self._cached_len == cur_len:
            return
        self._by_id = {}
        self._by_email = {}
        self._by_email_digits = {}
        self._by_tokens = {}
        for cand in inactive_records:
            if cand.identifier and cand.identifier not in self._by_id:
                self._by_id[cand.identifier] = cand
            if cand.email_low and cand.email_low not in self._by_email:
                self._by_email[cand.email_low] = cand
            if cand.email_low:
                for seq in extract_long_digit_sequences(cand.email_low):
                    self._by_email_digits.setdefault(seq, cand)
            if len(cand.tokens) >= 2 and cand.tokens not in self._by_tokens:
                self._by_tokens[cand.tokens] = cand
        self._cached_list_id = cur_id
        self._cached_len = cur_len

    def find_match(
        self, target: TargetRecord, inactive_records: Sequence[CandidateRecord]
    ) -> InactiveRecordMatch | None:
        if not inactive_records:
            return None
        self._ensure_index(inactive_records)
        if target.identifier and target.identifier in self._by_id:
            return InactiveRecordMatch(record=self._by_id[target.identifier], via="IDENTIFICADOR_EXATO")
        if target.email_low and target.email_low in self._by_email:
            return InactiveRecordMatch(record=self._by_email[target.email_low], via="EMAIL_EXATO")
        if target.identifier and target.identifier in self._by_email_digits:
            cand = self._by_email_digits[target.identifier]
            if email_contains_identifier(cand.email_low, target.identifier):
                return InactiveRecordMatch(record=cand, via="IDENTIFICADOR_NO_EMAIL")
        if target.email_low:
            for seq in extract_long_digit_sequences(target.email_low):
                if seq in self._by_id and email_contains_identifier(target.email_low, seq):
                    return InactiveRecordMatch(record=self._by_id[seq], via="IDENTIFICADOR_NO_EMAIL")
        if len(target.tokens) >= 2 and target.tokens in self._by_tokens:
            return InactiveRecordMatch(record=self._by_tokens[target.tokens], via="NOME_COMPLETO_EXATO")
        return None
