"""Motor genérico de reconciliação multi-sinal em duas passadas com Blocker e DIP."""

from __future__ import annotations

import math
import threading
from collections import Counter, defaultdict
from collections.abc import Callable, Sequence
from typing import Any, Protocol

import pandas as pd

from .models import (
    CandidateRecord,
    MatchContext,
    MatchEvaluation,
    ReconciliationOptions,
    ReconciliationResult,
    ReferenceIndex,
    TargetRecord,
)
from .normalizers import (
    classify_identifier_error,
    clean_digits,
    email_domain,
    email_local_alpha,
    extract_long_digit_sequences,
    normalize_name,
    parse_float,
    significant_tokens,
    string_bigrams,
)
from .readers import COLUMN_ALIASES, detect_column, resolve_extra_columns
from .rules import (
    DefaultInactiveRecordMatcher,
    InactiveRecordMatcher,
    RulePipeline,
    create_default_registry,
)


class CandidateBlocker(Protocol):
    """Contrato Strategy para pré-filtrar candidatos sem perda (reduz custo quadrático)."""

    def build(self, candidates: Sequence[CandidateRecord]) -> None: ...

    def get_candidates(self, target: TargetRecord) -> Sequence[CandidateRecord]: ...


class FullScanBlocker:
    """Estratégia sem filtro (O(N*M)); segura para pipelines com regras customizadas arbitrárias."""

    def __init__(self) -> None:
        self._all: tuple[CandidateRecord, ...] = ()

    def build(self, candidates: Sequence[CandidateRecord]) -> None:
        self._all = tuple(candidates)

    def get_candidates(self, target: TargetRecord) -> Sequence[CandidateRecord]:
        return self._all


class MultiKeyBlocker:
    """Blocker sem perda para R0–R9 usando ID, e-mail, sequências numéricas e bigramas do 1º token."""

    def __init__(self) -> None:
        self._by_id: dict[str, list[CandidateRecord]] = defaultdict(list)
        self._by_email: dict[str, list[CandidateRecord]] = defaultdict(list)
        self._by_email_digits: dict[str, list[CandidateRecord]] = defaultdict(list)
        self._by_first_bigram: dict[str, list[CandidateRecord]] = defaultdict(list)

    def build(self, candidates: Sequence[CandidateRecord]) -> None:
        self._by_id.clear()
        self._by_email.clear()
        self._by_email_digits.clear()
        self._by_first_bigram.clear()

        for cand in candidates:
            if cand.identifier:
                self._by_id[cand.identifier].append(cand)
            if cand.email_low:
                self._by_email[cand.email_low].append(cand)
                for seq in extract_long_digit_sequences(cand.email_low):
                    self._by_email_digits[seq].append(cand)
            if cand.first_token:
                for bg in string_bigrams(cand.first_token):
                    self._by_first_bigram[bg].append(cand)

    def get_candidates(self, target: TargetRecord) -> Sequence[CandidateRecord]:
        seen: set[int] = set()
        result: list[CandidateRecord] = []

        def add_all(items: Sequence[CandidateRecord]) -> None:
            for item in items:
                if item.idx not in seen:
                    seen.add(item.idx)
                    result.append(item)

        if target.identifier:
            add_all(self._by_id.get(target.identifier, ()))
            add_all(self._by_email_digits.get(target.identifier, ()))
        if target.email_low:
            add_all(self._by_email.get(target.email_low, ()))
            for seq in extract_long_digit_sequences(target.email_low):
                add_all(self._by_id.get(seq, ()))
        if target.first_token:
            for bg in string_bigrams(target.first_token):
                add_all(self._by_first_bigram.get(bg, ()))

        return result


class ReferenceIndexBuilder:
    """Constrói o índice oficial de referência para proteção anti-colisão."""

    @staticmethod
    def build(df_ref: pd.DataFrame | None, col_id: str | None, col_nome: str | None) -> ReferenceIndex:
        if df_ref is None or df_ref.empty or not col_id or not col_nome:
            return ReferenceIndex(enabled=False)

        by_identifier: dict[str, str] = {}
        name_counts: Counter[tuple[str, ...]] = Counter()
        first_surname_counts: Counter[tuple[str, str]] = Counter()

        col_id_pos = df_ref.columns.get_loc(col_id)
        col_nome_pos = df_ref.columns.get_loc(col_nome)
        for row in df_ref.itertuples(index=False, name=None):
            ident = clean_digits(row[col_id_pos])
            raw_nome = row[col_nome_pos]
            norm = normalize_name(raw_nome)
            toks = tuple(significant_tokens(norm))
            if ident:
                by_identifier[ident] = str(raw_nome).strip()
            if toks:
                name_counts[toks] += 1
                first = toks[0]
                for s in set(toks[1:]):
                    first_surname_counts[(first, s)] += 1

        return ReferenceIndex(
            by_identifier=by_identifier,
            name_counts=name_counts,
            first_surname_counts=first_surname_counts,
            enabled=True,
        )


class CandidateRecordsLoader:
    """Converte o DataFrame da base candidata em registros ativos e inativos."""

    @staticmethod
    def _is_candidate_active(
        row: tuple[Any, ...],
        prio_val: float,
        pos_act: Sequence[int],
        options: ReconciliationOptions,
    ) -> bool:
        if not options.filtrar_candidatos_ativos:
            return True
        if prio_val > options.valor_minimo_ativo:
            return True
        return math.isclose(options.valor_minimo_ativo, 0.0, abs_tol=1e-9) and any(
            parse_float(row[p]) > 0 for p in pos_act
        )

    @staticmethod
    def _build_candidate_record(
        row: tuple[Any, ...],
        positions: tuple[int | None, int | None, int | None, Sequence[tuple[str, int]]],
        prio_val: float,
        idx: int,
        is_active: bool,
    ) -> CandidateRecord:
        pos_id, pos_nome, pos_email, pos_extras = positions
        raw_id = str(row[pos_id]).strip() if pos_id is not None else ""
        nome_raw = str(row[pos_nome]).strip() if pos_nome is not None else ""
        email_raw = str(row[pos_email]).strip() if pos_email is not None else ""
        norm_n = normalize_name(nome_raw)
        return CandidateRecord(
            idx=idx,
            identifier=clean_digits(raw_id),
            raw_identifier=raw_id,
            name=nome_raw,
            norm_name=norm_n,
            tokens=tuple(significant_tokens(norm_n)),
            email=email_raw,
            email_low=email_raw.lower(),
            email_alpha=email_local_alpha(email_raw),
            email_domain=email_domain(email_raw),
            priority_value=round(prio_val, 2),
            extra_fields=tuple((c, row[p]) for c, p in pos_extras),
            is_active=is_active,
        )

    @classmethod
    def load(
        cls,
        df_cand: pd.DataFrame,
        cols: dict[str, str | None],
        extra_cols: Sequence[str],
        options: ReconciliationOptions,
    ) -> tuple[list[CandidateRecord], list[CandidateRecord]]:
        active: list[CandidateRecord] = []
        inactive: list[CandidateRecord] = []

        act_extra_cols = resolve_extra_columns(df_cand, options.colunas_atividade_extra, exclude=set())
        pos_id = df_cand.columns.get_loc(cols["candidata_id"]) if cols["candidata_id"] else None
        pos_nome = df_cand.columns.get_loc(cols["candidata_nome"]) if cols["candidata_nome"] else None
        pos_email = df_cand.columns.get_loc(cols["candidata_email"]) if cols["candidata_email"] else None
        pos_prio = (
            df_cand.columns.get_loc(cols["candidata_valor_prioridade"])
            if cols["candidata_valor_prioridade"]
            else None
        )
        pos_act = [df_cand.columns.get_loc(c) for c in act_extra_cols]
        pos_extras = [(c, df_cand.columns.get_loc(c)) for c in extra_cols]
        positions = (pos_id, pos_nome, pos_email, pos_extras)

        for row in df_cand.itertuples(index=False, name=None):
            prio_val = parse_float(row[pos_prio]) if pos_prio is not None else 0.0
            is_active = cls._is_candidate_active(row, prio_val, pos_act, options)
            target_list = active if is_active else inactive
            rec = cls._build_candidate_record(row, positions, prio_val, len(target_list), is_active)
            target_list.append(rec)

        return active, inactive


def format_match_row(
    target: TargetRecord,
    candidate: CandidateRecord,
    ev: MatchEvaluation,
    extra_records_note: str,
    expected_id_len: int,
    has_priority_col: bool,
) -> dict[str, Any]:
    """Serializa um par avaliado mantendo campos-chave e extras configurados das duas bases."""
    row: dict[str, Any] = {
        "identificador_principal": target.identifier,
        "nome_principal": target.name,
    }
    if target.email:
        row["email_principal"] = target.email
    for col_name, val in target.extra_fields:
        key = col_name if col_name not in row else f"{col_name}_principal"
        row[key] = val

    row.update(
        {
            "SITUACAO": ev.situacao,
            "TIPO_DIVERGENCIA_ID": classify_identifier_error(
                target.identifier, candidate.identifier, expected_id_len
            ),
            "REGRA_MATCH": ev.rule,
            "CONFIANCA": ev.confidence,
            "EXPLICACAO_HUMANA": ev.explanation,
            "OUTROS_REGISTROS_ASSOCIADOS": extra_records_note,
            "identificador_candidata": candidate.identifier,
            "nome_candidata": candidate.name,
            "email_candidata": candidate.email,
        }
    )
    if has_priority_col:
        row["valor_prioridade_candidata"] = candidate.priority_value

    for col_name, val in candidate.extra_fields:
        key = col_name if col_name not in row else f"{col_name}_candidata"
        row[key] = val

    return row


class ReconciliationEngine:
    """Orquestrador genérico de reconciliação multi-sinal em duas passadas (SRP + DIP)."""

    def __init__(
        self,
        rule_pipeline: RulePipeline | None = None,
        inactive_matcher: InactiveRecordMatcher | None = None,
        blocker: CandidateBlocker | None = None,
    ) -> None:
        self._custom_pipeline = rule_pipeline is not None
        self._pipeline = rule_pipeline or create_default_registry().build_pipeline()
        self._inactive_matcher = inactive_matcher or DefaultInactiveRecordMatcher()
        self._blocker = blocker

    def _select_blocker(self) -> CandidateBlocker:
        if self._blocker is not None:
            return self._blocker
        return FullScanBlocker() if self._custom_pipeline else MultiKeyBlocker()

    @staticmethod
    def _detect_all_columns(
        df_principal: pd.DataFrame,
        df_candidata: pd.DataFrame,
        df_referencia: pd.DataFrame | None,
        col_cfg: dict[str, Any],
    ) -> tuple[dict[str, str | None], dict[str, str | None], str | None, str | None]:
        target_cols = {
            key: detect_column(
                df_principal,
                col_cfg.get(key, ""),
                COLUMN_ALIASES[key][0],
                key,
                "base_principal",
                COLUMN_ALIASES[key][1],
            )
            for key in ("principal_id", "principal_nome", "principal_email")
        }
        cand_cols = {
            key: detect_column(
                df_candidata,
                col_cfg.get(key, ""),
                COLUMN_ALIASES[key][0],
                key,
                "base_candidata",
                COLUMN_ALIASES[key][1],
            )
            for key in (
                "candidata_id",
                "candidata_nome",
                "candidata_email",
                "candidata_valor_prioridade",
            )
        }
        if df_referencia is None or df_referencia.empty:
            return target_cols, cand_cols, None, None
        ref_id_col = detect_column(
            df_referencia,
            col_cfg.get("referencia_id", ""),
            COLUMN_ALIASES["referencia_id"][0],
            "referencia_id",
            "base_referencia_oficial",
            True,
        )
        ref_nome_col = detect_column(
            df_referencia,
            col_cfg.get("referencia_nome", ""),
            COLUMN_ALIASES["referencia_nome"][0],
            "referencia_nome",
            "base_referencia_oficial",
            True,
        )
        return target_cols, cand_cols, ref_id_col, ref_nome_col

    @staticmethod
    def _build_target_record(
        seq_idx: int,
        prow: tuple[Any, ...],
        positions: tuple[int | None, int | None, int | None, Sequence[tuple[str, int]]],
    ) -> TargetRecord | None:
        p_pos_id, p_pos_nome, p_pos_email, p_pos_extras = positions
        raw_id = str(prow[p_pos_id]).strip() if p_pos_id is not None else ""
        t_id = clean_digits(raw_id)
        t_nome = str(prow[p_pos_nome]).strip() if p_pos_nome is not None else ""
        t_email = str(prow[p_pos_email]).strip() if p_pos_email is not None else ""
        if not t_id and not t_nome and not t_email:
            return None
        t_norm = normalize_name(t_nome)
        return TargetRecord(
            row_idx=seq_idx,
            identifier=t_id,
            raw_identifier=raw_id,
            name=t_nome,
            norm_name=t_norm,
            tokens=tuple(significant_tokens(t_norm)),
            email=t_email,
            email_low=t_email.lower(),
            email_alpha=email_local_alpha(t_email),
            email_domain=email_domain(t_email),
            extra_fields=tuple((c, prow[p]) for c, p in p_pos_extras),
        )

    def _evaluate_target_candidates(
        self,
        target: TargetRecord,
        blocker: CandidateBlocker,
        match_ctx: MatchContext,
    ) -> list[tuple[MatchEvaluation, CandidateRecord]]:
        candidates: list[tuple[MatchEvaluation, CandidateRecord]] = []
        for cand in blocker.get_candidates(target):
            ev = self._pipeline.evaluate(target, cand, match_ctx)
            if ev is not None:
                candidates.append((ev, cand))
        candidates.sort(
            key=lambda item: (item[0].tier == "ALTA", item[0].confidence, item[1].priority_value),
            reverse=True,
        )
        return candidates

    def _run_first_pass(
        self,
        df_principal: pd.DataFrame,
        positions: tuple[int | None, int | None, int | None, Sequence[tuple[str, int]]],
        blocker: CandidateBlocker,
        match_ctx: MatchContext,
        inactive_records: Sequence[CandidateRecord],
        has_priority_col: bool,
        on_progress: Callable[[int, int, str], None] | None,
        cancel_event: threading.Event | None,
    ) -> tuple[
        list[dict[str, Any]],
        list[dict[str, Any]],
        list[tuple[TargetRecord, list[tuple[MatchEvaluation, CandidateRecord]]]],
        set[int],
        int,
    ]:
        options = match_ctx.options
        confirmed_rows: list[dict[str, Any]] = []
        audit_rows: list[dict[str, Any]] = []
        pending: list[tuple[TargetRecord, list[tuple[MatchEvaluation, CandidateRecord]]]] = []
        claimed: set[int] = set()
        empty_skipped = 0
        total_rows = len(df_principal)

        for seq_idx, prow in enumerate(df_principal.itertuples(index=False, name=None)):
            self._check_progress_and_cancel(seq_idx, total_rows, on_progress, cancel_event)
            target = self._build_target_record(seq_idx, prow, positions)
            if target is None:
                empty_skipped += 1
                continue
            candidates = self._evaluate_target_candidates(target, blocker, match_ctx)
            for ev, cand in candidates:
                audit_rows.append(
                    format_match_row(target, cand, ev, "", options.tamanho_id_esperado, has_priority_col)
                )
            high_cands = [c for c in candidates if c[0].tier == "ALTA"]
            if not high_cands:
                pending.append((target, candidates))
                continue
            best_ev, best_cand = high_cands[0]
            claimed.add(best_cand.idx)
            extra_note = self._build_confirmed_extra_note(target, candidates, inactive_records, options)
            confirmed_rows.append(
                format_match_row(
                    target, best_cand, best_ev, extra_note, options.tamanho_id_esperado, has_priority_col
                )
            )

        return confirmed_rows, audit_rows, pending, claimed, empty_skipped

    @staticmethod
    def _check_progress_and_cancel(
        seq_idx: int,
        total_rows: int,
        on_progress: Callable[[int, int, str], None] | None,
        cancel_event: threading.Event | None,
    ) -> None:
        if cancel_event is not None and cancel_event.is_set():
            raise RuntimeError("Reconciliacao cancelada pelo usuario.")
        if on_progress is not None and (seq_idx == 0 or (seq_idx + 1) % 50 == 0 or seq_idx + 1 == total_rows):
            on_progress(
                seq_idx + 1,
                max(total_rows, 1),
                f"Analisando registro {seq_idx + 1} de {total_rows}...",
            )

    def _build_confirmed_extra_note(
        self,
        target: TargetRecord,
        candidates: Sequence[tuple[MatchEvaluation, CandidateRecord]],
        inactive_records: Sequence[CandidateRecord],
        options: ReconciliationOptions,
    ) -> str:
        inactive_match = (
            self._inactive_matcher.find_match(target, inactive_records)
            if (options.buscar_em_inativos_quando_sem_match and inactive_records)
            else None
        )
        extra_count = len(candidates) - 1 + (1 if inactive_match is not None else 0)
        if extra_count > 0:
            return f"Sim ({extra_count} outro(s) registro(s) associado(s); veja Auditoria)"
        return "Não"

    @staticmethod
    def _build_unmatched_row(
        target: TargetRecord,
        inactive_match: Any,
        check_inactive: bool,
    ) -> dict[str, Any]:
        row: dict[str, Any] = {
            "identificador_principal": target.identifier,
            "nome_principal": target.name,
        }
        if target.email:
            row["email_principal"] = target.email
        for col_name, val in target.extra_fields:
            key = col_name if col_name not in row else f"{col_name}_principal"
            row[key] = val
        if check_inactive:
            row.update(
                {
                    "REGISTRO_INATIVO_LOCALIZADO": "SIM" if inactive_match else "NÃO",
                    "COMO_ENCONTRADO_INATIVO": inactive_match.via if inactive_match else "",
                    "ID_INATIVO": inactive_match.record.identifier if inactive_match else "",
                    "NOME_INATIVO": inactive_match.record.name if inactive_match else "",
                    "EMAIL_INATIVO": inactive_match.record.email if inactive_match else "",
                }
            )
        return row

    def _run_second_pass(
        self,
        pending: Sequence[tuple[TargetRecord, list[tuple[MatchEvaluation, CandidateRecord]]]],
        claimed: set[int],
        inactive_records: Sequence[CandidateRecord],
        options: ReconciliationOptions,
        has_priority_col: bool,
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        review_rows: list[dict[str, Any]] = []
        unmatched_rows: list[dict[str, Any]] = []
        check_inactive = bool(options.buscar_em_inativos_quando_sem_match and inactive_records)

        for target, candidates in pending:
            remaining = [(ev, cand) for ev, cand in candidates if cand.idx not in claimed]
            if remaining:
                for ev, cand in remaining[:3]:
                    row_dict = format_match_row(
                        target,
                        cand,
                        ev,
                        f"{len(remaining)} candidato(s)",
                        options.tamanho_id_esperado,
                        has_priority_col,
                    )
                    row_dict["DECISAO_EQUIPE (APROVAR / REJEITAR)"] = ""
                    review_rows.append(row_dict)
                continue
            inactive_match = (
                self._inactive_matcher.find_match(target, inactive_records) if check_inactive else None
            )
            unmatched_rows.append(self._build_unmatched_row(target, inactive_match, check_inactive))
        return review_rows, unmatched_rows

    @staticmethod
    def _sort_output_frames(
        confirmed_rows: list[dict[str, Any]],
        review_rows: list[dict[str, Any]],
        unmatched_rows: list[dict[str, Any]],
    ) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
        confirmed_df = pd.DataFrame(confirmed_rows)
        if not confirmed_df.empty:
            confirmed_df["_sort_sit"] = (
                confirmed_df["SITUACAO"] != "IDENTIFICADOR_DIVERGENTE_RECUPERADO"
            ).astype(int)
            cols = ["_sort_sit"]
            asc = [True]
            if "valor_prioridade_candidata" in confirmed_df.columns:
                cols.append("valor_prioridade_candidata")
                asc.append(False)
            confirmed_df = confirmed_df.sort_values(
                by=[*cols, "nome_principal"], ascending=[*asc, True]
            ).drop(columns=["_sort_sit"])

        review_df = pd.DataFrame(review_rows)
        if not review_df.empty:
            cols = ["CONFIANCA"]
            asc = [False]
            if "valor_prioridade_candidata" in review_df.columns:
                cols.append("valor_prioridade_candidata")
                asc.append(False)
            review_df = review_df.sort_values(by=[*cols, "nome_principal"], ascending=[*asc, True])

        unmatched_df = pd.DataFrame(unmatched_rows)
        if not unmatched_df.empty:
            cols = []
            asc = []
            if "REGISTRO_INATIVO_LOCALIZADO" in unmatched_df.columns:
                cols.append("REGISTRO_INATIVO_LOCALIZADO")
                asc.append(False)
            unmatched_df = unmatched_df.sort_values(by=[*cols, "nome_principal"], ascending=[*asc, True])

        return confirmed_df, review_df, unmatched_df

    @staticmethod
    def _build_stats(
        ctx_cfg: dict[str, Any],
        total_principal: int,
        empty_skipped: int,
        total_candidata: int,
        active_count: int,
        inactive_count: int,
        orphan_active_count: int,
        reference_enabled: bool,
        confirmed_df: pd.DataFrame,
        review_df: pd.DataFrame,
        unmatched_df: pd.DataFrame,
    ) -> dict[str, Any]:
        return {
            "nome_base_principal": ctx_cfg.get("nome_base_principal", "Base Principal"),
            "nome_base_candidata": ctx_cfg.get("nome_base_candidata", "Base Candidata"),
            "total_base_principal": total_principal - empty_skipped,
            "linhas_vazias_ignoradas": empty_skipped,
            "total_base_candidata": total_candidata,
            "candidatos_ativos": active_count,
            "candidatos_inativos": inactive_count,
            "candidatos_orfaos_ativos": orphan_active_count,
            "protecao_anti_colisao": (
                "Ativada" if reference_enabled else "Desativada (base_referencia_oficial não informada)"
            ),
            "confirmados_total": len(confirmed_df),
            "confirmados_id_recuperado": (
                int((confirmed_df["SITUACAO"] == "IDENTIFICADOR_DIVERGENTE_RECUPERADO").sum())
                if not confirmed_df.empty
                else 0
            ),
            "confirmados_id_correto": (
                int((confirmed_df["SITUACAO"] == "IDENTIFICADOR_JA_CORRETO").sum())
                if not confirmed_df.empty
                else 0
            ),
            "revisao_manual_registros": (
                int(review_df[["identificador_principal", "nome_principal"]].drop_duplicates().shape[0])
                if not review_df.empty
                else 0
            ),
            "revisao_manual_linhas": len(review_df),
            "sem_correspondencia_total": len(unmatched_df),
            "sem_correspondencia_em_inativos": (
                int((unmatched_df["REGISTRO_INATIVO_LOCALIZADO"] == "SIM").sum())
                if (not unmatched_df.empty and "REGISTRO_INATIVO_LOCALIZADO" in unmatched_df.columns)
                else 0
            ),
        }

    def reconcile(
        self,
        df_principal: pd.DataFrame,
        df_candidata: pd.DataFrame,
        df_referencia: pd.DataFrame | None,
        config: dict[str, Any],
        on_progress: Callable[[int, int, str], None] | None = None,
        cancel_event: threading.Event | None = None,
    ) -> ReconciliationResult:
        ctx_cfg = config.get("contexto", {})
        col_cfg = config.get("colunas", {})
        options = ReconciliationOptions.from_dict(config.get("opcoes", {}))

        target_cols, cand_cols, ref_id_col, ref_nome_col = self._detect_all_columns(
            df_principal, df_candidata, df_referencia, col_cfg
        )
        reference_index = ReferenceIndexBuilder.build(df_referencia, ref_id_col, ref_nome_col)
        match_ctx = MatchContext(reference_index=reference_index, options=options)

        principal_extras = resolve_extra_columns(
            df_principal, col_cfg.get("principal_extras", []), {v for v in target_cols.values() if v}
        )
        cand_extras = resolve_extra_columns(
            df_candidata, col_cfg.get("candidata_extras", []), {v for v in cand_cols.values() if v}
        )
        active_records, inactive_records = CandidateRecordsLoader.load(
            df_candidata, cand_cols, cand_extras, options
        )
        blocker = self._select_blocker()
        blocker.build(active_records)

        orphan_active_count = sum(
            1
            for rec in active_records
            if not (reference_index.enabled and rec.identifier in reference_index.by_identifier)
        )
        p_positions = (
            df_principal.columns.get_loc(target_cols["principal_id"])
            if target_cols["principal_id"]
            else None,
            df_principal.columns.get_loc(target_cols["principal_nome"])
            if target_cols["principal_nome"]
            else None,
            df_principal.columns.get_loc(target_cols["principal_email"])
            if target_cols["principal_email"]
            else None,
            [(c, df_principal.columns.get_loc(c)) for c in principal_extras],
        )
        has_priority_col = cand_cols["candidata_valor_prioridade"] is not None

        confirmed_rows, audit_rows, pending, claimed, empty_skipped = self._run_first_pass(
            df_principal,
            p_positions,
            blocker,
            match_ctx,
            inactive_records,
            has_priority_col,
            on_progress,
            cancel_event,
        )
        review_rows, unmatched_rows = self._run_second_pass(
            pending, claimed, inactive_records, options, has_priority_col
        )
        confirmed_df, review_df, unmatched_df = self._sort_output_frames(
            confirmed_rows, review_rows, unmatched_rows
        )
        stats = self._build_stats(
            ctx_cfg,
            len(df_principal),
            empty_skipped,
            len(df_candidata),
            len(active_records),
            len(inactive_records),
            orphan_active_count,
            reference_index.enabled,
            confirmed_df,
            review_df,
            unmatched_df,
        )
        return ReconciliationResult(
            confirmed=confirmed_df,
            review=review_df,
            unmatched=unmatched_df,
            audit=pd.DataFrame(audit_rows),
            stats=stats,
            report_title=ctx_cfg.get("titulo_relatorio", "Relatório de Reconciliação Multi-Sinal"),
        )
