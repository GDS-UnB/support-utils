# Indice Mestre da Documentacao Tecnica — `support-utils`

Bem-vindo ao portal tecnico do repositorio **`support-utils`** (Guardiões da Saúde — UnB). Esta documentacao segue a organizacao **Diátaxis** (*Tutoriais, Guias Praticos, Referencia Tecnica e Explicacoes*) com navegacao objetiva inspirada na **Arch Linux Wiki**.

---

## 1. Comecar (Tutoriais e Visao Geral)
- [Guia de Uso Rapido (Usuarios Nao Tecnicos)](../README.md)
- [Arquitetura Geral e Diagramas C4](ARQUITETURA_GERAL.md)
- [Guia de Contribuicao](../CONTRIBUTING.md)
- [Historico de Versoes (CHANGELOG)](../CHANGELOG.md)

## 2. Guias Praticos (How-To)
- [Resolucao de Problemas (Troubleshooting)](TROUBLESHOOTING.md) — **Sintoma → Causa Provavel → Diagnostico → Solucao**
- [Como Evoluir e Substituir Bibliotecas](EVOLUCAO.md) — receitas passo a passo para `PdfTableExtractor`, `FieldValidator`, `StringSimilarityBackend` e novas telas no Hub
- [Guia de CI (GitHub Actions) e Ativacao do SonarCloud](GUIA_SONARCLOUD_E_CI.md)

## 3. Referencia por Modulo
- [Conversor PDF (`src/support_utils/pdf_converter/`)](modulos/conversor-pdf.md)
- [Unificador UNION Posicional (`src/support_utils/unifier/`)](modulos/unificador-bds.md)
- [Reconciliador Multi-Sinal e Applier (`src/support_utils/reconciler/`)](modulos/reconciliador.md)
  - [Arquitetura Interna e Algoritmos do Reconciliador](modulos/reconciliador-algoritmos.md)
- [Disciplina GDS / UnB (`src/support_utils/workflows/disciplina_gds/`)](modulos/disciplina-gds.md)
- [Hub Grafico Unificado (`src/support_utils/hub/`)](modulos/hub-grafico.md)

## 4. Explicacoes e Decisoes Arquiteturais (ADRs)
- [ADR-001: Remocao Definitiva de `sinc-datasets-fuzzy/`](adr/ADR-001-remocao-sinc-datasets-fuzzy.md)
- [ADR-002: Camada Compartilhada `core/` (ex-`support_core/`)](adr/ADR-002-camada-compartilhada-support-core.md)
- [ADR-003: Hub Grafico Unificado em MVP + Bootstrap Unico](adr/ADR-003-hub-gui-bootstrap-unico.md)
- [ADR-004: Isolamento da Disciplina GDS em `workflows/disciplina_gds/`](adr/ADR-004-workflows-disciplina-gds.md)
- [ADR-005: Migracao para Layout PEP 517 `src/support_utils/` e Lockfile Unificado](adr/ADR-005-layout-src-pacote-unico.md)
- [ADR-006: Isolamento de Tarefas Pesadas em Processo Filho e Fila Segura no Hub](adr/ADR-006-isolamento-processos-fila-hub.md)
- [ADR-007: Alinhamento Hibrido Multi-Sinal (`ColumnAligner`) no Unificador](adr/ADR-007-alinhamento-hibrido-schema-matching.md)
- [ADR-008: Otimizacao de Renderizacao, DPI Multiplataforma e Lista Nativa no Hub](adr/ADR-008-otimizacao-renderizacao-dpi-hub.md)
- [ADR-009: Distribuicao de Executaveis Standalone (PyInstaller --onedir + Inno Setup)](adr/ADR-009-distribuicao-executaveis-pyinstaller-inno-setup.md)

## 5. Seguranca, Privacidade e Conformidade
- [Politica de Seguranca e Privacidade (LGPD)](../SECURITY_AND_PRIVACY.md)
