# Changelog

Todas as mudanças relevantes do **`support-utils`** (Guardiões da Saúde — UnB) são registradas neste arquivo.
O formato segue [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/) e o versionamento segue [Semantic Versioning](https://semver.org/lang/pt-BR/).

---

## [1.1.0] - 2026-12-30

Adiciona distribuição de **executáveis standalone** para Windows e Linux (sem necessidade de instalar Python nem internet na máquina do usuário).

### Adicionado
- **Empacotamento `PyInstaller --onedir` + `Inno Setup 6` (`packaging/`, `ADR-009`):**
  - `packaging/entrypoint.py` com `multiprocessing.freeze_support()`, proteção de `stdout`/`stderr` para modo `--windowed` e flag `--self-check` (valida pacotes, temas do CustomTkinter, DLL nativa do `pdfium`, `configs/` e worker `spawn` real).
  - `packaging/support_utils.spec` reproduzível com `upx=False`, exclusão explícita de módulos de dev/testes e metadados `VSVersionInfo` no Windows.
  - `packaging/windows/installer.iss` (Inno Setup 6, `PrivilegesRequired=lowest`, PT-BR, instala em `%LocalAppData%\Programs` sem pedir admin, menu iniciar, atalho opcional e desinstalador).
  - `packaging/linux/instalar_atalho.sh` e `README_LINUX.txt` para o pacote `.tar.gz` (gera atalho `.desktop` com caminho absoluto).
- **Automação multi-SO no GitHub Actions:**
  - `.github/workflows/release.yml` ampliado com `build-windows` (`setup.exe` + `portable.zip`), `build-linux` (`.tar.gz`), `SHA256SUMS.txt` unificado e atestação SLSA (`actions/attest-build-provenance`).
  - `.github/workflows/build-smoke.yml` validando builds Windows e Linux + `--self-check` automaticamente em PRs que alterem empacotamento/dependências.
- **Suporte a execução congelada em `src/`:**
  - `get_app_root()` centralizado em `src/support_utils/core/os_utils.py` (com testes unitários em `tests/test_core.py`) e adotado pelas fachadas de `pdf_converter`, `unifier` e `reconciler`.
- **Grupo opcional `build = ["pyinstaller>=6.10"]`** em `pyproject.toml` (travado em `uv.lock`, fora de `requirements.txt`).
- **Documentação atualizada:** `ADR-009`, `README.md` (3 opções de download priorizando executáveis), `docs/INDEX.md`, `docs/GUIA_SONARCLOUD_E_CI.md`, `docs/TROUBLESHOOTING.md` e `SECURITY_AND_PRIVACY.md`.

### Alterado
- Versão do pacote promovida de `1.0.0` para `1.1.0` (com teste de sincronismo contra `pyproject.toml` em `tests/test_cli.py`).

---

## [1.0.0] - 2026-12-29

Primeira versão estável unificada da Central de Suporte (`src/support_utils/`).

### Adicionado
- **Hub Gráfico Unificado (`src/support_utils/hub/`):**
  - Lançadores únicos de duplo clique (`executar_suporte.bat` no Windows e `executar_suporte.sh` no Linux/macOS) com splash de auto-bootstrap (`bootstrap_splash.py`, 100% `tkinter` stdlib) que cria `.venv/` e instala `requirements.txt` apenas na 1ª execução ou após atualizações.
  - Arquitetura MVP desacoplada (`Presenters` headless + `Views` com carregamento *lazy* + chrome fixo fora do scroll), barra de status com indicador `"● "` de tarefa ativa e confirmação ao fechar com processamento em andamento.
  - Controle de **Per-Monitor DPI v2** no Windows (`src/support_utils/hub/dpi.py`) com *debounce* de `350 ms` pós-arraste, tipografia em pixels reais, `NativeFontRegistry` em $O(1)$ para widgets `tk`/`ttk` e seletor de **Zoom (`90%`, `100%`, `110%`, `125%`)** na barra de status.
  - **Início (`HomeView`):** cartões simplificados sem jargão, atalho opcional do fluxo de fechamento e `wraplength` dinâmico.
  - **PDF para Planilha (`PdfView`):** processamento isolado em processo filho (`spawn` + `Queue` + polling `50 ms`), progresso granular em passe único, cancelamento imediato, seletor humano de modo de leitura (`default`/`lattice`/`stream`) e alerta amarelo para falhas parciais.
  - **Juntar Planilhas (`UnionView`):** seleção cumulativa com deduplicação de caminhos, `HybridSchemaAligner` (léxico + perfil de conteúdo + atribuição Húngara 1-para-1, `ADR-007`), reordenação híbrida (`⋮⋮` *Drag-and-Drop* + `ComboBox` numérico em `Ordem`), `✕` fixo à direita, **Desfazer**, editor expandido em 3 painéis com `ttk.Combobox` nativo, deduplicação opcional e prévia automática com *debounce*.
  - **Cruzar e Corrigir (`ReconcileView`):** execução isolada com cancelamento, nome de relatório editável, limpeza rápida da `Lista Oficial` e ajuda contextual dos presets.
  - **Aprovar e Gerar Base (`ApprovalView`):** linhas nativas `tk.*` com atualização *in-place* $O(1)$, filtros rápidos (`Revisão / Pend.`, `Todos`, `Alta conf.`, `Aprovados`, `Rejeitados`), busca sem acento, paginação de 25 registros (sem corte acima de 120), pop-up comparativo `Original × Proposta` (`DecisionDetailDialog`) com navegação `← Anterior` / `Próximo →`, guarda anti-conflito, saída editável e atalho direto para o Fechamento GDS.
  - **Disciplina GDS — Fechamento de Notas (`GdsView`):** workflow isolado (`src/support_utils/workflows/disciplina_gds/`), aritmética exata em `Decimal`, autodetecção de colunas, detecção de escala `0–100 → 0–10` com botão 1-clique, menções UnB (`SS/MS/MM/MI/II/SR`), arredondamento apenas em mudança de menção com `freq ≥ 75%`, contador de bloqueados e exclusão individual via duplo clique na prévia.
- **Testes automatizados de ponta a ponta e smoke GUI:**
  - `tests/helpers_synthetic.py`: gerador puro de PDF 1.4 binário (`pdfplumber`) e massa sintética LGPD-safe.
  - `tests/test_e2e_workflows.py`: jornada completa **PDF → UNION → Reconciliador → Aprovação → GDS** com validação `openpyxl` (`@` texto e auditoria), CLI em subprocesso real + validação dos 8 presets em `configs/`, e worker `spawn` com PDF real.
  - `tests/test_hub_gui_smoke.py`: smoke test estrutural das 6 abas (zero frames vazios `>= 100 px`, ciclo `ErrorCard`, paginação do `UNION`, Zoom e handoff entre abas), executado no CI no Windows e no Linux (`xvfb-run`).
- **Qualidade, Segurança (LGPD) e Release:**
  - Pipeline CI (`.github/workflows/ci.yml`) com Actions fixadas por SHA-1, `uv lock --check`, `scripts/sync_deps.py --check`, `ruff`, `mypy`, `scripts/check_pii.py`, `scripts/check_audit.py`, matriz Ubuntu/Windows × Python 3.10/3.12 e SonarCloud OIDC Secretless.
  - Pipeline de Release automática (`.github/workflows/release.yml`) gerando `.zip` limpo + `.sha256` a partir de tags `v*.*.*`, `.github/dependabot.yml` e `.github/PULL_REQUEST_TEMPLATE.md`.
- **Documentação técnica completa:** portal Diátaxis/Arch Wiki em `docs/` com 8 ADRs (`ADR-001` a `ADR-008`), `README.md` redesenhado, `CONTRIBUTING.md` e `SECURITY_AND_PRIVACY.md`.

### Alterado
- Migração definitiva para layout PEP 517 em `src/support_utils/` (`ADR-005`) com lockfile único (`pyproject.toml` + `uv.lock` → `requirements.txt`).
- Remoção do legado `sinc-datasets-fuzzy/` em favor do `reconciler/` (`ADR-001`).
- Versão do pacote promovida de `0.2.0` para `1.0.0`.

### Corrigido
- Eliminado o bloco vazio de `250 px` causado pelo `CTkFrame` padrão em `self._error_slot`, `ApprovalView._list_frame` e `UnionView._pager_bar` (preservando integralmente a exibição e fechamento do `ErrorCard`).
- Eliminado o congelamento/piscada ao alternar entre monitores com DPI diferente e o atraso de 2–3 s em *Aprovar e Gerar Base*.
- Corrigido o handoff `"Abrir no Fechamento GDS →"` (`GdsPresenter.load_file`): arquivos `Base_CORRIGIDA.xlsx` agora abrem automaticamente a aba `Base_Corrigida` em vez da aba inicial `Resumo` (descoberto pelo novo teste E2E).

---

## [0.1.0-legacy] - Preserved Tag

Versão legada anterior à unificação no layout `src/support_utils/` e no Hub Gráfico (preservada permanentemente na tag Git `v0.1.0-legacy`, já higienizada conforme a LGPD).
