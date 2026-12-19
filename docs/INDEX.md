# Indice Mestre da Documentacao Tecnica — `support-utils`

Bem-vindo ao portal tecnico do repositorio **`support-utils`** (Guardiões da Saúde — UnB). Esta documentacao segue a organizacao **Diátaxis** (*Tutoriais, Guias Praticos, Referencia Tecnica e Explicacoes*) com navegacao objetiva inspirada na **Arch Linux Wiki**.

---

## 1. Comecar (Tutoriais e Visao Geral)
- [Guia de Uso Rapido (Usuarios Nao Tecnicos)](../README.md)
- [Arquitetura Geral e Diagramas C4](ARQUITETURA_GERAL.md)
- [Guia de Contribuicao](../CONTRIBUTING.md)

## 2. Guias Praticos (How-To)
- [Resolucao de Problemas (Troubleshooting)](TROUBLESHOOTING.md) — **Sintoma → Causa Provavel → Diagnostico → Solucao**
- [Como Evoluir e Substituir Bibliotecas](EVOLUCAO.md) — receitas passo a passo para `PdfTableExtractor`, `FieldValidator`, `StringSimilarityBackend` e novas telas no Hub
- [Guia de CI (GitHub Actions) e Ativacao do SonarCloud](GUIA_SONARCLOUD_E_CI.md)

## 3. Referencia por Modulo
- [Conversor PDF (`conversor-pdfToCsv/`)](modulos/conversor-pdf.md)
- [Unificador UNION Posicional (`unificarBDs/`)](modulos/unificador-bds.md)
- [Reconciliador Multi-Sinal e Applier (`modulo-reconciliacao/`)](modulos/reconciliador.md)
- [Disciplina GDS / UnB (`workflows/disciplina_gds/`)](modulos/disciplina-gds.md)
- [Hub Grafico Unificado (`support_hub/`)](modulos/hub-grafico.md)

## 4. Explicacoes e Decisoes Arquiteturais (ADRs)
- [ADR-001: Remocao Definitiva de `sinc-datasets-fuzzy/`](adr/ADR-001-remocao-sinc-datasets-fuzzy.md)
- [ADR-002: Camada Compartilhada `support_core/`](adr/ADR-002-camada-compartilhada-support-core.md)
- [ADR-003: Hub Grafico Unificado em MVP + Bootstrap Unico](adr/ADR-003-hub-gui-bootstrap-unico.md)
- [ADR-004: Isolamento da Disciplina GDS em `workflows/disciplina_gds/`](adr/ADR-004-workflows-disciplina-gds.md)

## 5. Seguranca, Privacidade e Conformidade
- [Politica de Seguranca e Privacidade (LGPD)](../SECURITY_AND_PRIVACY.md)
