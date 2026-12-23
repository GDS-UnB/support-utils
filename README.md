# Central de Suporte — Guardioes da Saude (UnB)

Repositorio de ferramentas praticas da equipe do **Guardiões da Saúde (UnB)** para trabalhar com listas de presenca em PDF, planilhas de eventos, reconciliacao de cadastros e fechamento de notas — **sem precisar saber programar**.

---

## Como comecar (1 duplo clique)

- **Windows:** de um duplo clique em **`executar_suporte.bat`**.
- **Linux / macOS:** execute **`./executar_suporte.sh`**.

Na **primeira vez**, uma janela grafica baixa e prepara automaticamente tudo o que o programa precisa. Nas proximas vezes, a janela principal abre diretamente em menos de 1 segundo.

> **Seguranca dos seus arquivos:** nenhuma ferramenta modifica suas planilhas originais. Sempre criamos um novo arquivo de saida com os resultados e uma aba de auditoria.

---

## Qual ferramenta devo usar?

```mermaid
flowchart TD
    Q["O que voce precisa fazer hoje?"] --> A{"Recebeu uma lista em PDF?"}
    A -->|Sim| M1["PDF para Planilha\n(CSV compativel com Excel / XLSX)"]
    A -->|Nao| B{"Quer juntar varias planilhas\num embaixo da outra (PowerBI)?"}
    B -->|Sim| M2["Juntar Planilhas (UNION)\n(alinha colunas por ordem + nomes finais)"]
    B -->|Nao| C{"Precisa cruzar duas planilhas\ncom matricula errada ou faltando?"}
    C -->|Sim| M3["Cruzar e Corrigir -> Aprovar e Gerar Base"]
    C -->|Nao| M4["Disciplina GDS (UnB):\nFechamento de Notas, Mencoes e Arredondamento"]
```

| Ferramenta no Menu | Para que serve (em linguagem simples) | Funciona sozinha? |
| --- | --- | :---: |
| **PDF para Planilha** | Transforma listas de presenca/tabelas em PDF em CSV/Excel com acentos certos. | Sim |
| **Juntar Planilhas (UNION)** | Empilha varios CSVs/XLSXs (ex.: eventos do semestre para o PowerBI), escolhendo a ordem e o nome final das colunas. | Sim |
| **Cruzar e Corrigir Planilhas** | Encontra correspondencias entre duas bases usando ID, e-mail, nome e lista oficial anti-colisao. | Sim |
| **Aprovar e Gerar Base Corrigida** | Permite aprovar casos de alta confianca em lote, decidir os ambiguos e gerar a planilha final pronta para envio. | Sim (com relatorio `.xlsx`) |
| **Disciplina GDS — Fechamento de Notas** | Converte escala `0–100 → 0–10`, calcula mencoes UnB (`SS/MS/MM/MI/II/SR`) e arredonda ate `X` decimos apenas quando mudar de mencao (`freq >= 75%`). | Sim |

---

## Versao Anterior (Contingencia)

Caso precise da versao legada anterior a unificacao no Hub Grafico (quando apenas o modulo de reconciliacao seguia estrutura modular), ela esta preservada permanentemente na tag **`v0.1.0-legacy`** (ja higienizada conforme a LGPD):

- **Baixar diretamente em `.zip`:** [`v0.1.0-legacy.zip`](https://github.com/GDS-UnB/support-utils/archive/refs/tags/v0.1.0-legacy.zip)
- **Navegar pelas tags do repositorio:** [github.com/GDS-UnB/support-utils/tags](https://github.com/GDS-UnB/support-utils/tags)
- **Via Git (desenvolvedores):** `git checkout v0.1.0-legacy`

---

## Estrutura do Repositorio

```text
support-utils/
├── executar_suporte.bat / .sh      # Lancadores unicos (duplo clique)
├── pyproject.toml / uv.lock        # Metadados, CLI unificada e lockfile cross-platform
├── requirements.txt                # Derivado automaticamente de uv.lock (scripts/sync_deps.py)
├── src/support_utils/              # Pacote unico em snake_case (layout PEP 517)
│   ├── cli.py                      # CLI: support-utils {hub,pdf,unificar,reconciliar,gds}
│   ├── core/                       # I/O, normalizacao, config, bootstrap e logging
│   ├── pdf_converter/              # Extracao PDF -> CSV/XLSX
│   ├── unifier/                    # UNION posicional e validacao de bases
│   ├── reconciler/                 # Reconciliacao multi-sinal e aplicador de revisoes
│   ├── workflows/disciplina_gds/   # Regras isoladas da disciplina GDS (UnB)
│   └── hub/                        # Hub Grafico (MVP + CustomTkinter + Splash)
├── configs/                        # Presets e exemplos JSON centralizados
├── tests/                          # Suite completa de testes automatizados (isolada de src/)
├── scripts/                        # Verificacoes de CI (check_pii, check_audit, sync_deps)
└── docs/                           # Portal tecnico (Diátaxis / Arch Wiki + ADRs)
```

---

## Documentacao Tecnica (para desenvolvedores e mantenedores)

- **[Portal Tecnico (`docs/INDEX.md`)](docs/INDEX.md):** indice mestre no padrao Diátaxis / Arch Wiki.
- **[Arquitetura Geral (`docs/ARQUITETURA_GERAL.md`)](docs/ARQUITETURA_GERAL.md):** diagramas C4, Ports & Adapters e camadas.
- **[Resolucao de Problemas (`docs/TROUBLESHOOTING.md`)](docs/TROUBLESHOOTING.md):** sintomas, causas e solucoes rapidas.
- **[Guia de Contribuicao (`CONTRIBUTING.md`)](CONTRIBUTING.md):** setup com `uv`, testes, sincronizacao de dependencias e PRs.
- **[Seguranca e LGPD (`SECURITY_AND_PRIVACY.md`)](SECURITY_AND_PRIVACY.md):** politica anti-PII e procedimento de resposta a incidentes.
- **[CI e SonarCloud (`docs/GUIA_SONARCLOUD_E_CI.md`)](docs/GUIA_SONARCLOUD_E_CI.md):** como operar o Quality Gate e OIDC Secretless.

---

## Licenca

Distribuido sob a licenca [MIT](LICENSE).
