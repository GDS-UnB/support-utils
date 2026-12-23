"""Testes unitários, multi-cenário, Blocker e extensibilidade SOLID/GoF."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import openpyxl
import pandas as pd

from support_utils.reconciler import (
    CandidateRecord,
    ExporterFactory,
    FullScanBlocker,
    MatchContext,
    MatchEvaluation,
    MultiKeyBlocker,
    ReconciliationEngine,
    TabularReaderFactory,
    TargetRecord,
    create_default_registry,
)
from support_utils.reconciler import facade as rec


def _sr_style_cfg() -> dict:
    return {
        "contexto": {
            "titulo_relatorio": "Relatório Teste SR",
            "nome_base_principal": "SR",
            "nome_base_candidata": "App",
        },
        "arquivos": {},
        "colunas": {
            "principal_id": "matricula",
            "principal_nome": "nome",
            "principal_email": "",
            "principal_extras": ["NotaFinal"],
            "candidata_id": "matricula_limpa",
            "candidata_nome": "nome",
            "candidata_email": "email",
            "candidata_valor_prioridade": "nota_parcial_100",
            "candidata_extras": ["usuario_id", "identificador_externo"],
            "referencia_id": "MATRÍCULA",
            "referencia_nome": "NOME",
        },
        "opcoes": {
            "filtrar_candidatos_ativos": True,
            "valor_minimo_ativo": 0.0,
            "tamanho_id_esperado": 9,
            "distancia_maxima_id": 2,
            "limiar_fuzzy_revisao_manual": 85,
            "dominios_institucionais": ["unb.br"],
            "bloquear_id_divergente_sem_referencia": False,
            "buscar_em_inativos_quando_sem_match": True,
            "abrir_relatorio_ao_finalizar": False,
        },
    }


def _generic_presence_cfg() -> dict:
    return {
        "contexto": {
            "titulo_relatorio": "Presença x Lista Oficial",
            "nome_base_principal": "Presença",
            "nome_base_candidata": "Lista Oficial",
        },
        "arquivos": {},
        "colunas": {
            "principal_id": "",
            "principal_nome": "",
            "principal_email": "",
            "principal_extras": ["*"],
            "candidata_id": "",
            "candidata_nome": "",
            "candidata_email": "",
            "candidata_valor_prioridade": "",
            "candidata_extras": [],
            "referencia_id": "",
            "referencia_nome": "",
        },
        "opcoes": {
            "filtrar_candidatos_ativos": False,
            "tamanho_id_esperado": 9,
            "distancia_maxima_id": 2,
            "limiar_fuzzy_revisao_manual": 85,
            "dominios_institucionais": ["unb.br"],
            "bloquear_id_divergente_sem_referencia": False,
            "buscar_em_inativos_quando_sem_match": False,
            "abrir_relatorio_ao_finalizar": False,
        },
    }


class TestHelpers(unittest.TestCase):
    def test_normalization_and_tokens(self) -> None:
        norm = rec.normalize_name("  Ana Lúcia Vieira dos Santos  ")
        self.assertEqual(norm, "ANA LUCIA VIEIRA DOS SANTOS")
        self.assertEqual(rec.significant_tokens(norm), ["ANA", "LUCIA", "VIEIRA", "SANTOS"])

    def test_classify_identifier_error_with_custom_expected_len(self) -> None:
        self.assertEqual(rec.classify_identifier_error("200000001", "200000001"), "IDENTIFICADOR_JA_CORRETO")
        self.assertEqual(rec.classify_identifier_error("200000001", ""), "ID_CANDIDATA_VAZIO")
        self.assertEqual(rec.classify_identifier_error("", "200000001"), "ID_PRINCIPAL_VAZIO")
        self.assertEqual(rec.classify_identifier_error("200000001", "90000000001"), "PROVAVEL_CPF")
        self.assertEqual(rec.classify_identifier_error("200000040", "200000049"), "ERRO_1_DIGITO")
        self.assertEqual(
            rec.classify_identifier_error("205000050", "200050050"), "ERRO_2_DIGITOS_OU_INVERSAO"
        )
        self.assertEqual(rec.classify_identifier_error("123456", "123457", expected_len=6), "ERRO_1_DIGITO")


class TestReconciliationRules(unittest.TestCase):
    def setUp(self) -> None:
        self.cfg = _sr_style_cfg()

    def _run(
        self,
        principal_rows: list[dict],
        candidata_rows: list[dict],
        ref_rows: list[dict] | None = None,
        cfg: dict | None = None,
    ) -> dict:
        df_p = pd.DataFrame(principal_rows)
        df_c = pd.DataFrame(candidata_rows)
        df_r = pd.DataFrame(ref_rows) if ref_rows is not None else None
        return rec.reconcile_datasets(df_p, df_c, df_r, cfg or self.cfg)

    def test_r0_exact_email_r1_exact_id_and_bidirectional_r2(self) -> None:
        principal = [
            {"matricula": "200000001", "nome": "BRUNO NOGUEIRA TESTE", "email": "", "NotaFinal": "0"},
            {"matricula": "200000002", "nome": "Leticia Exemplo", "email": "", "NotaFinal": "10"},
            {"matricula": "", "nome": "Carlos", "email": "carlos.oficial@exemplo.local", "NotaFinal": "0"},
            {"matricula": "", "nome": "Ana", "email": "200000003@aluno.unb.br", "NotaFinal": "0"},
        ]
        candidata = [
            {
                "usuario_id": "1",
                "identificador_externo": "",
                "matricula_limpa": "",
                "nome": "Bruno Nogueira",
                "email": "bruno.pessoal@exemplo.local",
                "nota_parcial_100": "0",
            },
            {
                "usuario_id": "2",
                "identificador_externo": "90000000001",
                "matricula_limpa": "90000000001",
                "nome": "Bruno",
                "email": "200000001@aluno.unb.br",
                "nota_parcial_100": "32.99",
            },
            {
                "usuario_id": "3",
                "identificador_externo": "200000002",
                "matricula_limpa": "200000002",
                "nome": "Leticia Exemplo",
                "email": "leticia.teste@exemplo.local",
                "nota_parcial_100": "55.14",
            },
            {
                "usuario_id": "4",
                "identificador_externo": "999999999",
                "matricula_limpa": "999999999",
                "nome": "Carlos Apelido",
                "email": "CARLOS.OFICIAL@EXEMPLO.LOCAL",
                "nota_parcial_100": "40.0",
            },
            {
                "usuario_id": "5",
                "identificador_externo": "200000003",
                "matricula_limpa": "200000003",
                "nome": "Ana Maria",
                "email": "anamaria.teste@exemplo.local",
                "nota_parcial_100": "50.0",
            },
        ]
        cfg = json.loads(json.dumps(self.cfg))
        cfg["colunas"]["principal_email"] = "email"
        res = self._run(principal, candidata, cfg=cfg)
        conf = res["confirmed"].set_index("nome_principal")
        self.assertEqual(conf.loc["BRUNO NOGUEIRA TESTE", "REGRA_MATCH"], "R2_IDENTIFICADOR_NO_EMAIL")
        self.assertEqual(conf.loc["Leticia Exemplo", "REGRA_MATCH"], "R1_IDENTIFICADOR_EXATO")
        self.assertEqual(conf.loc["Carlos", "REGRA_MATCH"], "R0_EMAIL_EXATO")
        self.assertEqual(conf.loc["Ana", "REGRA_MATCH"], "R2_IDENTIFICADOR_NO_EMAIL")

    def test_anti_collision_and_r4_r5_recover_cases(self) -> None:
        ref = [
            {"MATRÍCULA": "200000010", "NOME": "CAMILA ROCHA OLIVEIRA"},
            {"MATRÍCULA": "200000011", "NOME": "CAMILA BARBARA DE OLIVEIRA ANDRADE"},
            {"MATRÍCULA": "200000020", "NOME": "HENRIQUE ANDRADE MACEDO"},
            {"MATRÍCULA": "200000030", "NOME": "HELENA ALENCAR MEIRA FONTES"},
            {"MATRÍCULA": "200000040", "NOME": "DIEGO BARBOSA LIMA ROCHA"},
            {"MATRÍCULA": "205000050", "NOME": "LIVIA SOUZA FERREIRA"},
        ]
        principal = [
            {"matricula": "200000010", "nome": "CAMILA ROCHA OLIVEIRA", "NotaFinal": "0"},
            {"matricula": "200000020", "nome": "HENRIQUE ANDRADE MACEDO", "NotaFinal": "0"},
            {"matricula": "200000030", "nome": "HELENA ALENCAR MEIRA FONTES", "NotaFinal": "0"},
            {"matricula": "200000040", "nome": "DIEGO BARBOSA LIMA ROCHA", "NotaFinal": "0"},
            {"matricula": "205000050", "nome": "LIVIA SOUZA FERREIRA", "NotaFinal": "0"},
        ]
        candidata = [
            {
                "usuario_id": "10",
                "identificador_externo": "200000011",
                "matricula_limpa": "200000011",
                "nome": "Camila Oliveira",
                "email": "camila.barbara.teste@exemplo.local",
                "nota_parcial_100": "2.73",
            },
            {
                "usuario_id": "11",
                "identificador_externo": "90000000002",
                "matricula_limpa": "90000000002",
                "nome": "Henrique Andrade",
                "email": "henriqueandrademacedo@exemplo.local",
                "nota_parcial_100": "58.57",
            },
            {
                "usuario_id": "12",
                "identificador_externo": "90000000003",
                "matricula_limpa": "90000000003",
                "nome": "Helena",
                "email": "helena.meira.teste@fac.unb.br",
                "nota_parcial_100": "28.55",
            },
            {
                "usuario_id": "13",
                "identificador_externo": "200000049",
                "matricula_limpa": "200000049",
                "nome": "Diego",
                "email": "diegolima.teste@exemplo.local",
                "nota_parcial_100": "70",
            },
            {
                "usuario_id": "14",
                "identificador_externo": "200050050",
                "matricula_limpa": "200050050",
                "nome": "Livia",
                "email": "liviaferreira.teste@exemplo.local",
                "nota_parcial_100": "16.36",
            },
        ]
        res = self._run(principal, candidata, ref)
        conf = res["confirmed"].set_index("identificador_principal")
        self.assertNotIn("200000010", conf.index)
        self.assertIn("200000010", set(res["unmatched"]["identificador_principal"]))

        self.assertEqual(conf.loc["200000020", "REGRA_MATCH"], "R5_NOME_PARCIAL_CORROBORADO_PELO_EMAIL")
        self.assertEqual(conf.loc["200000030", "REGRA_MATCH"], "R5_NOME_PARCIAL_EMAIL_INSTITUCIONAL")
        self.assertEqual(conf.loc["200000040", "REGRA_MATCH"], "R4_IDENTIFICADOR_PROXIMO_COM_NOME_OU_EMAIL")
        self.assertEqual(conf.loc["205000050", "REGRA_MATCH"], "R4_IDENTIFICADOR_PROXIMO_COM_NOME_OU_EMAIL")

    def test_manual_review_rules_and_homonyms(self) -> None:
        ref = [
            {"MATRÍCULA": "200000060", "NOME": "Marta Lucia Vieira dos Santos Cavalcante"},
            {"MATRÍCULA": "200000061", "NOME": "PAULO HUDSON VITAL DE OLIVEIRA COSTA"},
            {"MATRÍCULA": "200000062", "NOME": "JOAO DA SILVA"},
            {"MATRÍCULA": "200000063", "NOME": "JOAO DA SILVA"},
            {"MATRÍCULA": "200000064", "NOME": "MARIANA PEREIRA"},
            {"MATRÍCULA": "200000065", "NOME": "CARLOS EDUARDO CANCELLI"},
        ]
        principal = [
            {"matricula": "200000060", "nome": "Marta Lucia Vieira dos Santos Cavalcante", "NotaFinal": "0"},
            {"matricula": "200000061", "nome": "PAULO HUDSON VITAL DE OLIVEIRA COSTA", "NotaFinal": "0"},
            {"matricula": "200000062", "nome": "JOAO DA SILVA", "NotaFinal": "0"},
            {"matricula": "200000064", "nome": "MARIANA PEREIRA", "NotaFinal": "0"},
            {"matricula": "200000065", "nome": "CARLOS EDUARDO CANCELLI", "NotaFinal": "0"},
        ]
        candidata = [
            {
                "usuario_id": "20",
                "identificador_externo": "90000000004",
                "matricula_limpa": "90000000004",
                "nome": "Marta Lúcia Vieira dos Santos",
                "email": "martavieira.teste@exemplo.local",
                "nota_parcial_100": "12.88",
            },
            {
                "usuario_id": "21",
                "identificador_externo": "200000069",
                "matricula_limpa": "200000069",
                "nome": "paulo",
                "email": "paulo.teste@exemplo.local",
                "nota_parcial_100": "66.57",
            },
            {
                "usuario_id": "22",
                "identificador_externo": "000000000",
                "matricula_limpa": "000000000",
                "nome": "João da Silva",
                "email": "joaosilva.teste@exemplo.local",
                "nota_parcial_100": "40.0",
            },
            {
                "usuario_id": "23",
                "identificador_externo": "999999999",
                "matricula_limpa": "999999999",
                "nome": "Mariana Perera",
                "email": "mari.teste@exemplo.local",
                "nota_parcial_100": "50.0",
            },
            {
                "usuario_id": "24",
                "identificador_externo": "888888888",
                "matricula_limpa": "888888888",
                "nome": "Carlos",
                "email": "carloscancelli.teste@exemplo.local",
                "nota_parcial_100": "45.0",
            },
        ]
        res = self._run(principal, candidata, ref)
        rev = res["review"].set_index("identificador_principal")
        self.assertEqual(rev.loc["200000060", "REGRA_MATCH"], "R6_NOME_PARCIAL_FORTE_SEM_CONFLITO")
        self.assertEqual(rev.loc["200000061", "REGRA_MATCH"], "R7_IDENTIFICADOR_1_DIGITO_COM_PRIMEIRO_NOME")
        self.assertEqual(rev.loc["200000062", "REGRA_MATCH"], "R3_NOME_EXATO_COM_HOMONIMO")
        self.assertEqual(rev.loc["200000064", "REGRA_MATCH"], "R8_FUZZY_NOME_COMPLETO")
        self.assertEqual(rev.loc["200000065", "REGRA_MATCH"], "R9_NOME_PARCIAL_COM_SOBRENOME_NO_EMAIL")

    def test_r5_blocks_compound_first_name_plus_generic_email_and_two_pass_excludes_claimed(self) -> None:
        ref = [
            {"MATRÍCULA": "200000070", "NOME": "CLARA BEATRIZ SILVA FONTES"},
            {"MATRÍCULA": "200000071", "NOME": "Gabriela de Almeida Rocha"},
            {"MATRÍCULA": "200000072", "NOME": "GABRIEL ALMEIDA DE SOUZA"},
        ]
        principal = [
            {"matricula": "200000070", "nome": "CLARA BEATRIZ SILVA FONTES", "NotaFinal": "0"},
            {"matricula": "200000071", "nome": "Gabriela de Almeida Rocha", "NotaFinal": "0"},
            {"matricula": "200000072", "nome": "GABRIEL ALMEIDA DE SOUZA", "NotaFinal": "0"},
        ]
        candidata = [
            {
                "usuario_id": "30",
                "identificador_externo": "209876543",
                "matricula_limpa": "209876543",
                "nome": "Clara Beatriz",
                "email": "beatrizdasilvaficticio@exemplo.local",
                "nota_parcial_100": "21.77",
            },
            {
                "usuario_id": "31",
                "identificador_externo": "90000000005",
                "matricula_limpa": "90000000005",
                "nome": "Gabriela de Almeida Rocha",
                "email": "gabrielarocha.teste@exemplo.local",
                "nota_parcial_100": "30.0",
            },
        ]
        res = self._run(principal, candidata, ref)
        self.assertEqual(set(res["confirmed"]["identificador_principal"]), {"200000071"})
        self.assertTrue(res["review"].empty)
        self.assertEqual(set(res["unmatched"]["identificador_principal"]), {"200000070", "200000072"})

    def test_generic_presence_without_email_or_priority_and_empty_row(self) -> None:
        cfg = _generic_presence_cfg()
        presenca = [
            {"NOME": "", "MATRÍCULA": "", "letramento": "0"},
            {"NOME": "Joao Exemplo da Costa", "MATRÍCULA": "200000080", "letramento": "2"},
            {"NOME": "Pedro Modelo", "MATRÍCULA": "200000089", "letramento": "1"},
            {"NOME": "Lana Alves Cabral", "MATRÍCULA": "999999999", "letramento": "2"},
        ]
        lista_oficial = [
            {"MATRÍCULA": "200000080", "NOME": "JOAO EXEMPLO DA COSTA"},
            {"MATRÍCULA": "200000081", "NOME": "PEDRO MODELO"},
            {"MATRÍCULA": "200000082", "NOME": "LANA ALVES COSTA CABRAL"},
        ]
        res = self._run(presenca, lista_oficial, ref_rows=None, cfg=cfg)
        self.assertEqual(res["stats"]["linhas_vazias_ignoradas"], 1)
        self.assertEqual(res["stats"]["total_base_principal"], 3)
        conf = res["confirmed"].set_index("nome_principal")
        self.assertEqual(conf.loc["Joao Exemplo da Costa", "REGRA_MATCH"], "R1_IDENTIFICADOR_EXATO")
        self.assertEqual(conf.loc["Joao Exemplo da Costa", "letramento"], "2")
        self.assertEqual(conf.loc["Pedro Modelo", "REGRA_MATCH"], "R3_NOME_COMPLETO_EXATO")
        self.assertEqual(conf.loc["Pedro Modelo", "identificador_candidata"], "200000081")
        rev = res["review"].set_index("nome_principal")
        self.assertEqual(rev.loc["Lana Alves Cabral", "REGRA_MATCH"], "R6_NOME_PARCIAL_FORTE_SEM_CONFLITO")

    def test_blocker_equivalence_multikey_vs_fullscan(self) -> None:
        df_p = pd.DataFrame(
            [
                {"matricula": "200000001", "nome": "BRUNO NOGUEIRA TESTE", "NotaFinal": "0"},
                {"matricula": "200000040", "nome": "DIEGO BARBOSA LIMA ROCHA", "NotaFinal": "0"},
                {"matricula": "200000064", "nome": "MARIANA PEREIRA", "NotaFinal": "0"},
            ]
        )
        df_c = pd.DataFrame(
            [
                {
                    "usuario_id": "1",
                    "identificador_externo": "035",
                    "matricula_limpa": "90000000001",
                    "nome": "Bruno",
                    "email": "200000001@aluno.unb.br",
                    "nota_parcial_100": "32.99",
                },
                {
                    "usuario_id": "2",
                    "identificador_externo": "200000049",
                    "matricula_limpa": "200000049",
                    "nome": "Diego",
                    "email": "diegolima.teste@exemplo.local",
                    "nota_parcial_100": "70",
                },
                {
                    "usuario_id": "3",
                    "identificador_externo": "999",
                    "matricula_limpa": "999999999",
                    "nome": "Mariana Perera",
                    "email": "m.teste@exemplo.local",
                    "nota_parcial_100": "15",
                },
            ]
        )
        res_mk = ReconciliationEngine(blocker=MultiKeyBlocker()).reconcile(df_p, df_c, None, self.cfg)
        res_fs = ReconciliationEngine(blocker=FullScanBlocker()).reconcile(df_p, df_c, None, self.cfg)
        self.assertEqual(res_mk.stats, res_fs.stats)
        self.assertEqual(
            list(res_mk.confirmed["identificador_principal"]),
            list(res_fs.confirmed["identificador_principal"]),
        )
        self.assertEqual(
            list(res_mk.review["identificador_principal"]),
            list(res_fs.review["identificador_principal"]),
        )

    def test_legacy_config_migration_and_resolve_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            script_dir = root / "modulo"
            script_dir.mkdir()
            (root / "dados" / "fechamento").mkdir(parents=True)
            resolved = rec.resolve_path("dados/fechamento/reconciliacao_output", [script_dir, root])
            self.assertEqual(resolved, (root / "dados" / "fechamento" / "reconciliacao_output").resolve())

            legacy_json = root / "legacy.json"
            legacy_json.write_text(
                json.dumps(
                    {
                        "arquivos": {
                            "alunos_sr": "sr.csv",
                            "notas_app": "app.csv",
                            "lista_matriculados": "ref.csv",
                        },
                        "colunas": {"sr_matricula": "mat", "app_nota_parcial": "nota"},
                        "opcoes": {"nota_minima_atividade": 1.0},
                    }
                ),
                encoding="utf-8",
            )
            loaded = rec.load_config(legacy_json)
            self.assertEqual(loaded["arquivos"]["base_principal"], "sr.csv")
            self.assertEqual(loaded["arquivos"]["base_candidata"], "app.csv")
            self.assertEqual(loaded["arquivos"]["base_referencia_oficial"], "ref.csv")
            self.assertEqual(loaded["colunas"]["principal_id"], "mat")
            self.assertEqual(loaded["colunas"]["candidata_valor_prioridade"], "nota")
            self.assertTrue(loaded["opcoes"]["filtrar_candidatos_ativos"])
            self.assertEqual(loaded["opcoes"]["valor_minimo_ativo"], 1.0)

    def test_excel_export_creates_five_sheets(self) -> None:
        principal = [{"matricula": "200000001", "nome": "BRUNO NOGUEIRA TESTE", "NotaFinal": "0"}]
        candidata = [
            {
                "usuario_id": "2",
                "identificador_externo": "90000000001",
                "matricula_limpa": "90000000001",
                "nome": "Bruno",
                "email": "200000001@aluno.unb.br",
                "nota_parcial_100": "32.99",
            }
        ]
        res = self._run(principal, candidata)
        with tempfile.TemporaryDirectory() as tmp:
            out_file = Path(tmp) / "saida.xlsx"
            rec.export_report(res, out_file)
            self.assertTrue(out_file.exists())
            wb = openpyxl.load_workbook(out_file)
            self.assertEqual(
                wb.sheetnames,
                [
                    "Resumo",
                    "Confirmados_Alta_Confianca",
                    "Revisao_Manual",
                    "Sem_Correspondencia",
                    "Auditoria_Todas_Evidencias",
                ],
            )
            self.assertEqual(wb["Confirmados_Alta_Confianca"].max_row, 2)

    def test_non_integer_index_and_inactive_same_local_idx_counted(self) -> None:
        df_p = pd.DataFrame(
            [{"matricula": "200000201", "nome": "PESSOA INDICE TEXTO", "NotaFinal": "0"}],
            index=["row_a"],
        )
        df_c = pd.DataFrame(
            [
                {
                    "usuario_id": "1",
                    "identificador_externo": "200000201",
                    "matricula_limpa": "200000201",
                    "nome": "Pessoa Indice Texto",
                    "email": "ativo@exemplo.local",
                    "nota_parcial_100": "50.0",
                },
                {
                    "usuario_id": "2",
                    "identificador_externo": "200000201",
                    "matricula_limpa": "200000201",
                    "nome": "Pessoa Indice Texto",
                    "email": "inativo@exemplo.local",
                    "nota_parcial_100": "0",
                },
            ]
        )
        res = rec.reconcile_datasets(df_p, df_c, None, self.cfg)
        self.assertEqual(len(res["confirmed"]), 1)
        note = res["confirmed"].iloc[0]["OUTROS_REGISTROS_ASSOCIADOS"]
        self.assertIn("1 outro(s)", note)


class TestSolidAndDesignPatterns(unittest.TestCase):
    def setUp(self) -> None:
        self.cfg = _sr_style_cfg()

    def test_ocp_custom_rule_in_registry_respects_anti_collision(self) -> None:
        class CustomExternalIdRule:
            name = "R10_ID_EXTERNO_CUSTOM"
            priority = 25
            allow_reference_collision = False

            def evaluate(
                self, target: TargetRecord, candidate: CandidateRecord, ctx: MatchContext
            ) -> MatchEvaluation | None:
                if candidate.extra_dict().get("identificador_externo") == target.identifier:
                    return MatchEvaluation(
                        rule=self.name,
                        confidence=96.0,
                        tier="ALTA",
                        situacao="IDENTIFICADOR_DIVERGENTE_RECUPERADO",
                        explanation="Regra customizada OCP.",
                    )
                return None

        registry = create_default_registry().register(CustomExternalIdRule())
        engine = ReconciliationEngine(rule_pipeline=registry.build_pipeline())

        ref = pd.DataFrame(
            [
                {"MATRÍCULA": "200000101", "NOME": "ALUNO TESTE UM"},
                {"MATRÍCULA": "200000102", "NOME": "OUTRO MATRICULADO"},
            ]
        )
        principal = pd.DataFrame([{"matricula": "200000101", "nome": "ALUNO TESTE UM", "NotaFinal": "0"}])
        cand_orphan = pd.DataFrame(
            [
                {
                    "usuario_id": "100",
                    "identificador_externo": "200000101",
                    "matricula_limpa": "999999999",
                    "nome": "Apelido",
                    "email": "apelido@exemplo.local",
                    "nota_parcial_100": "45.0",
                }
            ]
        )
        res_ok = engine.reconcile(principal, cand_orphan, ref, self.cfg)
        self.assertEqual(res_ok.confirmed.iloc[0]["REGRA_MATCH"], "R10_ID_EXTERNO_CUSTOM")

        cand_collision = pd.DataFrame(
            [
                {
                    "usuario_id": "101",
                    "identificador_externo": "200000101",
                    "matricula_limpa": "200000102",
                    "nome": "Outro",
                    "email": "outro@exemplo.local",
                    "nota_parcial_100": "45.0",
                }
            ]
        )
        res_blocked = engine.reconcile(principal, cand_collision, ref, self.cfg)
        self.assertTrue(res_blocked.confirmed.empty)
        self.assertEqual(len(res_blocked.unmatched), 1)

    def test_ocp_reader_factory_and_exporter_factory(self) -> None:
        class TsvReader:
            def read(self, file_path: Path) -> pd.DataFrame:
                return pd.read_csv(file_path, sep="\t", dtype=str).fillna("")

        rf = TabularReaderFactory.create_default()
        rf.register(".tsv", TsvReader())
        ef = ExporterFactory.create_default()

        with tempfile.TemporaryDirectory() as tmp:
            tsv_path = Path(tmp) / "teste.tsv"
            tsv_path.write_text("matricula\tnome\n200000101\tMaria Teste\n", encoding="utf-8")
            df = rf.read(tsv_path)
            self.assertEqual(df.iloc[0]["matricula"], "200000101")

            engine = ReconciliationEngine()
            res = engine.reconcile(
                df,
                pd.DataFrame(
                    [
                        {
                            "usuario_id": "1",
                            "identificador_externo": "000",
                            "matricula_limpa": "000",
                            "nome": "Maria Teste",
                            "email": "maria.teste@exemplo.local",
                            "nota_parcial_100": "50.0",
                        }
                    ]
                ),
                None,
                self.cfg,
            )
            json_out = Path(tmp) / "relatorio.json"
            ef.export(res, json_out)
            data = json.loads(json_out.read_text(encoding="utf-8"))
            self.assertEqual(data["stats"]["confirmados_total"], 1)

    def test_dip_custom_inactive_matcher_injection(self) -> None:
        from support_utils.reconciler import InactiveRecordMatch

        class AlwaysFirstInactiveMatcher:
            def find_match(self, target: TargetRecord, inactive_records):
                return InactiveRecordMatch(record=inactive_records[0], via="CUSTOM_DIP")

        engine = ReconciliationEngine(inactive_matcher=AlwaysFirstInactiveMatcher())
        res = engine.reconcile(
            pd.DataFrame([{"matricula": "200000199", "nome": "Aluno Sem Nota", "NotaFinal": "0"}]),
            pd.DataFrame(
                [
                    {
                        "usuario_id": "77",
                        "identificador_externo": "",
                        "matricula_limpa": "",
                        "nome": "Qualquer",
                        "email": "q.teste@exemplo.local",
                        "nota_parcial_100": "0",
                    }
                ]
            ),
            None,
            self.cfg,
        )
        self.assertEqual(res.unmatched.iloc[0]["COMO_ENCONTRADO_INATIVO"], "CUSTOM_DIP")
        self.assertEqual(res.unmatched.iloc[0]["ID_INATIVO"], "")

    def test_custom_similarity_backend_and_json_audit(self) -> None:
        from support_utils.reconciler import (
            JsonSummaryExporter,
            get_default_similarity_backend,
            set_default_similarity_backend,
            token_matches,
        )

        class AlwaysMatchBackend:
            def ratio(self, a: str, b: str) -> float:
                return 100.0

            def token_sort_ratio(self, a: str, b: str) -> float:
                return 100.0

            def damerau_levenshtein_distance(self, a: str, b: str) -> int:
                return 0

        original = get_default_similarity_backend()
        try:
            set_default_similarity_backend(AlwaysMatchBackend())
            self.assertTrue(token_matches("ALFA", "ZZZZ"))
        finally:
            set_default_similarity_backend(original)

        res = ReconciliationEngine().reconcile(
            pd.DataFrame([{"matricula": "200000301", "nome": "Ana Teste", "NotaFinal": "0"}]),
            pd.DataFrame(
                [
                    {
                        "usuario_id": "1",
                        "identificador_externo": "200000301",
                        "matricula_limpa": "200000301",
                        "nome": "Ana Teste",
                        "email": "ana.teste@exemplo.local",
                        "nota_parcial_100": "80.0",
                    }
                ]
            ),
            None,
            self.cfg,
        )
        with tempfile.TemporaryDirectory() as tmp:
            out_json = Path(tmp) / "res.json"
            JsonSummaryExporter(include_audit=True).export(res, out_json)
            data = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertIn("audit", data)
            self.assertEqual(len(data["audit"]), 1)

    def test_inactive_matcher_o1_paths(self) -> None:
        from support_utils.reconciler import DefaultInactiveRecordMatcher

        def _make_cand(idx: int, ident: str, name: str, email: str) -> CandidateRecord:
            norm = rec.normalize_name(name)
            return CandidateRecord(
                idx=idx,
                identifier=ident,
                raw_identifier=ident,
                name=name,
                norm_name=norm,
                tokens=tuple(rec.significant_tokens(norm)),
                email=email,
                email_low=email.lower(),
                email_alpha="",
                email_domain="",
                priority_value=0.0,
                is_active=False,
            )

        inactives = [
            _make_cand(0, "200000401", "Pessoa Um", "um@exemplo.local"),
            _make_cand(1, "200000402", "Pessoa Dois", "200000403@aluno.unb.br"),
            _make_cand(2, "200000404", "Carlos Exemplo Teste", "carlos@exemplo.local"),
        ]
        matcher = DefaultInactiveRecordMatcher()

        def _make_target(ident: str, name: str, email: str) -> TargetRecord:
            norm = rec.normalize_name(name)
            return TargetRecord(
                row_idx=0,
                identifier=ident,
                raw_identifier=ident,
                name=name,
                norm_name=norm,
                tokens=tuple(rec.significant_tokens(norm)),
                email=email,
                email_low=email.lower(),
                email_alpha="",
                email_domain="",
            )

        m_id = matcher.find_match(_make_target("200000401", "X", ""), inactives)
        self.assertIsNotNone(m_id)
        self.assertEqual(m_id.via, "IDENTIFICADOR_EXATO")
        m_email = matcher.find_match(_make_target("", "X", "um@exemplo.local"), inactives)
        self.assertIsNotNone(m_email)
        self.assertEqual(m_email.via, "EMAIL_EXATO")
        m_in_email = matcher.find_match(_make_target("200000403", "X", ""), inactives)
        self.assertIsNotNone(m_in_email)
        self.assertEqual(m_in_email.via, "IDENTIFICADOR_NO_EMAIL")
        m_name = matcher.find_match(_make_target("999999999", "Carlos Exemplo Teste", ""), inactives)
        self.assertIsNotNone(m_name)
        self.assertEqual(m_name.via, "NOME_COMPLETO_EXATO")

    def test_review_decision_applier_end_to_end_and_conflict_guard(self) -> None:
        from support_utils.reconciler import ApprovalDecision, FieldUpdateSpec, ReviewDecisionApplier

        base_df = pd.DataFrame(
            [
                {"matricula": "200000501", "nome": "Ana Alta", "NotaFinal": "0", "OBS": "orig1"},
                {"matricula": "200000502", "nome": "Bruno Manual", "NotaFinal": "0", "OBS": "orig2"},
                {"matricula": "200000503", "nome": "Carla Intocada", "NotaFinal": "7.5", "OBS": "orig3"},
            ]
        )
        decisions = [
            ApprovalDecision(
                target_key="200000501",
                target_name="Ana Alta",
                candidate_row={"nota_parcial_10": "8.9"},
                decision="APROVAR",
                source_tier="ALTA_CONFIANCA",
                rule="R2_IDENTIFICADOR_NO_EMAIL",
            ),
            ApprovalDecision(
                target_key="200000502",
                target_name="Bruno Manual",
                candidate_row={"nota_parcial_10": "6.0"},
                decision="APROVAR",
                source_tier="REVISAO_MANUAL",
                rule="R6_NOME_PARCIAL_FORTE_SEM_CONFLITO",
            ),
            ApprovalDecision(
                target_key="200000503",
                target_name="Carla Intocada",
                candidate_row={"nota_parcial_10": "1.0"},
                decision="REJEITAR",
                source_tier="REVISAO_MANUAL",
                rule="R8_FUZZY_NOME_COMPLETO",
            ),
        ]
        applier = ReviewDecisionApplier()
        applied = applier.apply(
            base_df,
            key_column="matricula",
            decisions=decisions,
            field_updates=[FieldUpdateSpec(target_column="NotaFinal", source_column="nota_parcial_10")],
        )
        self.assertEqual(applied.corrected_df.iloc[0]["NotaFinal"], "8.9")
        self.assertEqual(applied.corrected_df.iloc[1]["NotaFinal"], "6.0")
        self.assertEqual(applied.corrected_df.iloc[2]["NotaFinal"], "7.5")
        self.assertEqual(applied.corrected_df.iloc[0]["OBS"], "orig1")
        self.assertEqual(len(applied.changelog_df), 2)
        self.assertEqual(applied.stats["aprovados_alta_confianca"], 1)
        self.assertEqual(applied.stats["aprovados_revisao_manual"], 1)
        self.assertEqual(applied.stats["rejeitados"], 1)

        with tempfile.TemporaryDirectory() as tmp:
            out_xlsx = applier.export_corrected(applied, Path(tmp) / "final.xlsx")
            wb = openpyxl.load_workbook(out_xlsx)
            self.assertEqual(wb.sheetnames, ["Resumo", "Base_Corrigida", "Auditoria_Alteracoes"])

        # Dupla aprovacao para o mesmo registro deve falhar com ValueError explicativo
        conflict_decisions = [
            decisions[1],
            ApprovalDecision(
                target_key="200000502",
                target_name="Bruno Manual",
                candidate_row={"nota_parcial_10": "9.0"},
                decision="APROVAR",
                source_tier="REVISAO_MANUAL",
                rule="R9_NOME_PARCIAL_COM_SOBRENOME_NO_EMAIL",
            ),
        ]
        with self.assertRaisesRegex(ValueError, "Conflito de decisao"):
            applier.apply(
                base_df,
                key_column="matricula",
                decisions=conflict_decisions,
                field_updates=[FieldUpdateSpec(target_column="NotaFinal", source_column="nota_parcial_10")],
            )

        # Leitura de planilha com DECISAO_EQUIPE
        conf_df = pd.DataFrame(
            [
                {
                    "identificador_principal": "200000501",
                    "nome_principal": "Ana Alta",
                    "SITUACAO": "IDENTIFICADOR_DIVERGENTE_RECUPERADO",
                    "REGRA_MATCH": "R2",
                    "CONFIANCA": 99.0,
                    "nota_parcial_10": "8.9",
                }
            ]
        )
        rev_df = pd.DataFrame(
            [
                {
                    "identificador_principal": "200000502",
                    "nome_principal": "Bruno Manual",
                    "SITUACAO": "REVISAO_MANUAL",
                    "REGRA_MATCH": "R6",
                    "CONFIANCA": 88.0,
                    "nota_parcial_10": "6.0",
                    "DECISAO_EQUIPE (APROVAR / REJEITAR)": "APROVAR",
                }
            ]
        )
        loaded_decs = applier.decisions_from_dataframes(conf_df, rev_df, approve_high_confidence=True)
        self.assertEqual([d.decision for d in loaded_decs], ["APROVAR", "APROVAR"])

    def test_facade_run_from_config_and_apply_review_cli(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_str:
            tmp = Path(tmp_str)
            base_csv = tmp / "base_cli.csv"
            cand_csv = tmp / "cand_cli.csv"
            base_csv.write_text(
                "matricula,nome,email,NotaFinal\n200000001,Ana Exemplo,ana@exemplo.local,0\n",
                encoding="utf-8-sig",
            )
            cand_csv.write_text(
                "matricula_limpa,nome,email,nota_parcial_100,nota_parcial_10,usuario_id,identificador_externo\n"
                "200000001,Ana Exemplo,ana@exemplo.local,89,8.9,10,u1\n",
                encoding="utf-8-sig",
            )
            cfg = _sr_style_cfg()
            cfg["colunas"]["candidata_extras"] = ["nota_parcial_10", "usuario_id", "identificador_externo"]
            cfg["arquivos"] = {
                "base_principal": str(base_csv),
                "base_candidata": str(cand_csv),
                "pasta_saida": str(tmp / "cli_out"),
                "nome_relatorio": "relatorio_cli",
            }
            cfg_file = tmp / "cfg_cli.json"
            cfg_file.write_text(json.dumps(cfg), encoding="utf-8")

            self.assertEqual(rec.main(["--config", str(cfg_file)]), 0)
            report_path = tmp / "cli_out" / "relatorio_cli.xlsx"
            self.assertTrue(report_path.exists())

            corrected_out = tmp / "cli_out" / "corrigida.xlsx"
            self.assertEqual(
                rec.main(
                    [
                        "--aplicar-revisao",
                        str(report_path),
                        "--base",
                        str(base_csv),
                        "--atualizar-colunas",
                        "NotaFinal=nota_parcial_10",
                        "--saida",
                        str(corrected_out),
                    ]
                ),
                0,
            )
            self.assertTrue(corrected_out.exists())
            self.assertEqual(rec.main(["--config", str(tmp / "nao_existe.json")]), 1)
            self.assertEqual(rec.main(["--aplicar-revisao", str(report_path)]), 1)


if __name__ == "__main__":
    unittest.main()
