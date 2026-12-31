<div align="center">

# 🛡️ Central de Suporte — Guardiões da Saúde (UnB)

Repositório de ferramentas práticas da equipe do **Guardiões da Saúde (UnB)** para listas de presença em PDF, unificação de planilhas de eventos, reconciliação multi-sinal de cadastros e fechamento de notas.

[![CI](https://github.com/GDS-UnB/support-utils/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/GDS-UnB/support-utils/actions/workflows/ci.yml)
[![Quality gate status](https://sonarcloud.io/api/project_badges/measure?project=GDS-UnB_support-utils&metric=alert_status)](https://sonarcloud.io/summary/new_code?id=GDS-UnB_support-utils)
[![Coverage](https://sonarcloud.io/api/project_badges/measure?project=GDS-UnB_support-utils&metric=coverage)](https://sonarcloud.io/summary/new_code?id=GDS-UnB_support-utils)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

[Como começar](#-como-começar-passo-a-passo) •
[Qual ferramenta usar](#-qual-ferramenta-devo-usar) •
[CLI](#-uso-rápido-pelo-terminal-cli-unificada) •
[Estrutura](#-estrutura-do-repositório) •
[Documentação](#-documentação-técnica) •
[Changelog](CHANGELOG.md) •
[Versão anterior](#-versão-anterior-contingência)

</div>

---

## 🚀 Como começar (passo a passo)

### Opção 1 — Instalador ou Portátil Windows *(Recomendada — sem instalar Python nem internet)*
Ideal para computadores Windows onde você só quer baixar e abrir:
1. Acesse a página de [**Releases (versão mais recente)**](https://github.com/GDS-UnB/support-utils/releases/latest).
2. Baixe **um** dos arquivos Windows:
   - **`support-utils-vX.Y.Z-windows-x64-setup.exe`** *(instalador)*: instala em `%LocalAppData%` (**sem pedir senha de administrador**), cria atalho no Menu Iniciar (e opcionalmente na Área de Trabalho) e inclui desinstalador padrão.
   - **`support-utils-vX.Y.Z-windows-x64-portable.zip`** *(portátil)*: extraia a pasta e dê duplo clique em `CentralSuporteGDS.exe`.
3. *Se o Windows Defender SmartScreen exibir aviso azul por ser um aplicativo universitário sem assinatura comercial, clique em **Mais informações → Executar assim mesmo**.*
   *(Opcional: confira a integridade do download usando `SHA256SUMS.txt` ou `gh attestation verify` — veja [`SECURITY_AND_PRIVACY.md`](SECURITY_AND_PRIVACY.md).)*

### Opção 2 — Pacote pronto para Linux *(sem instalar Python)*
1. Na página de [**Releases**](https://github.com/GDS-UnB/support-utils/releases/latest), baixe **`support-utils-vX.Y.Z-linux-x86_64.tar.gz`**.
2. Extraia e execute:
   ```bash
   tar -xzf support-utils-v*-linux-x86_64.tar.gz
   cd CentralSuporteGDS
   chmod +x CentralSuporteGDS
   ./CentralSuporteGDS
   ```

### Opção 3 — Código-fonte multiplataforma *(macOS, desenvolvedores ou download leve ~500 KB)*

#### 3.1 Pré-requisito: Python 3.10 ou superior
Verifique se o Python está instalado (`python --version` ou `py -3 --version`). Caso ainda não tenha:
- Baixe a versão mais recente em [python.org/downloads](https://www.python.org/downloads/).
- **Windows:** na primeira tela do instalador, marque **obrigatoriamente** a caixa **`Add python.exe to PATH`**.
- **Linux (Ubuntu/Debian):** certifique-se de ter o pacote gráfico instalado:
  ```bash
  sudo apt install python3-tk
  ```

#### 3.2 Baixar o projeto
- **Download direto em `.zip` (sem Git):** baixe `support-utils-vX.Y.Z-source.zip` em [**Releases**](https://github.com/GDS-UnB/support-utils/releases/latest) (ou clique em **`<> Code` → `Download ZIP`**) e **extraia toda a pasta** para um local fixo (ex.: `Documentos/support-utils`).
  > ⚠️ **Não** execute o arquivo de dentro da pasta compactada `.zip` sem extrair antes.
- **Clonar com Git (desenvolvedores / atualizações fáceis):**
  ```bash
  git clone https://github.com/GDS-UnB/support-utils.git
  cd support-utils
  ```

#### 3.3 Abrir a Central de Ferramentas
- **Windows:** dê um duplo clique em **`executar_suporte.bat`**.
- **Linux / macOS:** na primeira vez, libere a permissão de execução e rode:
  ```bash
  chmod +x executar_suporte.sh
  ./executar_suporte.sh
  ```

> **O que acontece na 1ª execução (Opção 3)?**
> Uma janela gráfica cria automaticamente o ambiente isolado `.venv/`, baixa as dependências testadas de [`requirements.txt`](requirements.txt) (internet necessária **apenas na 1ª vez** ou após atualizações) e registra o pacote. Nas próximas execuções, a Central abre **offline em menos de 1 segundo**.
>
> **Dica visual (Zoom e múltiplos monitores):** no Windows, a Central ajusta a nitidez automaticamente ao alternar entre monitores (*Per-Monitor DPI v2*). Em qualquer sistema (Windows, Linux ou macOS), você também pode usar o seletor **Zoom (`90%`–`125%`)** no canto inferior direito da barra de status.

> [!IMPORTANT]
> **Segurança e Privacidade (LGPD):** nenhuma ferramenta modifica suas planilhas originais — sempre são gerados novos arquivos de saída com aba de auditoria. Todo o processamento ocorre **100% localmente**, sem envio de dados para servidores externos.

---

## 🧭 Qual ferramenta devo usar?

```mermaid
flowchart TD
    Q["O que você precisa fazer hoje?"] --> A{"Recebeu uma lista em PDF?"}
    A -->|Sim| M1["PDF para Planilha\n(CSV UTF-8 BOM / Excel)"]
    A -->|Não| B{"Quer juntar várias planilhas\numa embaixo da outra (Power BI)?"}
    B -->|Sim| M2["Juntar Planilhas (UNION)\n(alinha colunas por ordem + nomes finais)"]
    B -->|Não| C{"Precisa cruzar duas planilhas\ncom matrícula errada ou faltando?"}
    C -->|Sim| M3["Cruzar e Corrigir → Aprovar e Gerar Base"]
    C -->|Não| M4["Disciplina GDS (UnB):\nFechamento de Notas, Menções e Arredondamento"]
```

| Ferramenta no Menu | Para que serve | Entrada → Saída | Independente? |
| --- | --- | --- | :---: |
| **PDF para Planilha** | Extrai tabelas de listas de presença/PDFs (arquivo único ou pasta inteira) preservando acentos no Excel PT-BR. | `.pdf` → `.csv` / `.xlsx` | Sim |
| **Juntar Planilhas (UNION)** | Empilha vários CSVs/XLSXs (ex.: eventos do semestre para o Power BI), escolhendo a ordem e o nome final das colunas. | vários `.csv`/`.xlsx` → consolidado + auditoria | Sim |
| **Cruzar e Corrigir Planilhas** | Encontra correspondências entre duas bases usando ID, e-mail, nome e lista oficial anti-colisão (`R0`–`R9`). | 2 bases (+ ref. opcional) → relatório `.xlsx`/`.json` | Sim |
| **Aprovar e Gerar Base Corrigida** | Permite aprovar casos de alta confiança em lote, decidir os ambíguos e gerar a planilha final pronta para envio. | base + relatório `.xlsx` → base corrigida + auditoria | Sim (com relatório) |
| **Disciplina GDS — Fechamento de Notas** | Converte escala `0–100 → 0–10`, calcula menções UnB (`SS/MS/MM/MI/II/SR`) e arredonda até `X` décimos apenas quando mudar de menção (`freq ≥ 75%`). | planilha de notas → notas finais + auditoria | Sim |

---

<details>
<summary><h2>💻 Uso rápido pelo terminal (CLI unificada)</h2></summary>

Após preparar o ambiente pela 1ª vez (ou configurar o ambiente dev via [`CONTRIBUTING.md`](CONTRIBUTING.md)):

```bash
# Windows (PowerShell): $env:PYTHONPATH="src"  |  Linux/macOS: export PYTHONPATH=src
python -m support_utils --help

# Abrir o Hub Gráfico (opcionalmente em uma aba específica)
python -m support_utils --aba reconciliar

# Executar módulos diretamente sem abrir a janela
python -m support_utils pdf --input <arquivo_ou_pasta.pdf> --formato ambos
python -m support_utils unificar --input-dir <pasta> [--config configs/unifier/default_unb.json]
python -m support_utils reconciliar --config configs/reconciler/default.json
python -m support_utils gds --input <notas.csv> --scale-mode converter_0_100_para_0_10 --preview-only
```

</details>

---

## 📁 Estrutura do Repositório

```text
support-utils/
├── executar_suporte.bat / .sh      # Lançadores únicos (duplo clique)
├── pyproject.toml / uv.lock        # Metadados, CLI unificada e lockfile cross-platform
├── requirements.txt                # Derivado automaticamente de uv.lock (scripts/sync_deps.py)
├── src/support_utils/              # Pacote único em snake_case (layout PEP 517)
│   ├── cli.py                      # CLI: support-utils {hub,pdf,unificar,reconciliar,gds}
│   ├── core/                       # I/O, normalização, config, bootstrap e logging
│   ├── pdf_converter/              # Extração PDF → CSV/XLSX
│   ├── unifier/                    # UNION posicional e validação de bases
│   ├── reconciler/                 # Reconciliação multi-sinal e aplicador de revisões
│   ├── workflows/disciplina_gds/   # Regras isoladas da disciplina GDS (UnB)
│   └── hub/                        # Hub Gráfico (MVP + CustomTkinter + Splash)
├── configs/                        # Presets e exemplos JSON centralizados
├── packaging/                      # PyInstaller spec, entrypoint e instalador Inno Setup
├── tests/                          # Suíte completa de testes automatizados (isolada de src/)
├── scripts/                        # Verificações de CI (check_pii, check_audit, sync_deps)
└── docs/                           # Portal técnico (Diátaxis / Arch Wiki + ADRs)
```

---

## 📚 Documentação Técnica

| Documento | Conteúdo |
| --- | --- |
| [**Portal Técnico (`docs/INDEX.md`)**](docs/INDEX.md) | Índice mestre no padrão Diátaxis / Arch Wiki. |
| [**Arquitetura Geral**](docs/ARQUITETURA_GERAL.md) | Diagramas C4, Ports & Adapters e pontos de extensão (`Protocol` + `Registry`). |
| [**Como Evoluir e Trocar Bibliotecas**](docs/EVOLUCAO.md) | Receitas práticas para substituir `pdfplumber`, `RapidFuzz`, validadores ou adicionar abas ao Hub. |
| [**Resolução de Problemas**](docs/TROUBLESHOOTING.md) | Sintoma → Causa provável → Diagnóstico → Solução. |
| [**Guia de Contribuição (`CONTRIBUTING.md`)**](CONTRIBUTING.md) | Setup com `uv`, sincronização de dependências, commits incrementais e PRs. |
| [**Histórico de Versões (`CHANGELOG.md`)**](CHANGELOG.md) | Notas da versão atual (`v1.1.0`) e mudanças anteriores. |
| [**Segurança e LGPD (`SECURITY_AND_PRIVACY.md`)**](SECURITY_AND_PRIVACY.md) | Política anti-PII, cadeia de suprimentos no CI e resposta a incidentes. |
| [**CI e SonarCloud**](docs/GUIA_SONARCLOUD_E_CI.md) | Como funciona o pipeline GitHub Actions e o Quality Gate com OIDC Secretless. |

---

## 🗂️ Versão Anterior (Contingência)

Caso precise da versão legada anterior à unificação no Hub Gráfico (quando apenas o módulo de reconciliação seguia estrutura modular), ela está preservada permanentemente na tag **`v0.1.0-legacy`** (já higienizada conforme a LGPD):

- **Baixar diretamente em `.zip`:** [`v0.1.0-legacy.zip`](https://github.com/GDS-UnB/support-utils/archive/refs/tags/v0.1.0-legacy.zip)
- **Navegar pelas tags:** [github.com/GDS-UnB/support-utils/tags](https://github.com/GDS-UnB/support-utils/tags)
- **Via Git:** `git checkout v0.1.0-legacy`

---

<div align="center">

Distribuído sob a licença [MIT](LICENSE) · Qualidade monitorada continuamente por

[![SonarQube Cloud](https://sonarcloud.io/images/project_badges/sonarcloud-light.svg)](https://sonarcloud.io/summary/new_code?id=GDS-UnB_support-utils)

</div>
