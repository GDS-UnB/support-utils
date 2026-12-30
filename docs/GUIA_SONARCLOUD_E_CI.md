# Guia de CI (GitHub Actions) e Ativacao do SonarCloud

Este guia explica como o pipeline de integracao continua (`.github/workflows/ci.yml`) funciona e como operar o **SonarCloud** no repositorio `GDS-UnB/support-utils`.

---

## 1. Como o CI funciona hoje

O workflow `.github/workflows/ci.yml` executa automaticamente em cada `push` ou `pull_request` para `main`:

1. **Dependencias reproduziveis (`uv` + `uv.lock`):**
   - Todas as GitHub Actions estao fixadas por **SHA-1 completo de 40 caracteres** (protege contra alteracao de tags mutaveis / regra `githubactions:S7637`).
   - Dependencias instaladas via `uv sync --locked --extra dev --no-build` (sem executar `setup.py` arbitrario e travado ao `uv.lock` / regras `githubactions:S8541`, `S8544` e `text:S8565`).
2. **`quality-and-security` (Ubuntu, Python 3.12):**
   - `uv lock --check` e `python scripts/sync_deps.py --check` (garante sincronismo zero-drift entre `pyproject.toml`, `uv.lock` e `requirements.txt`).
   - `ruff check .` e `ruff format --check .` (lint e formatacao).
   - `mypy src scripts` (checagem estatica de tipos).
   - `python scripts/check_pii.py` (bloqueia e-mails pessoais e CPFs validos fora de fixtures sinteticas).
   - `python scripts/check_audit.py` (verifica vulnerabilidades corrigiveis no `requirements.txt`).
3. **`tests` (Windows e Ubuntu × Python 3.10 e 3.12):**
   - Executa `pytest --cov=src/support_utils --cov=scripts --cov-report=xml:coverage.xml --cov-report=term-missing` — incluindo testes E2E, integracao e smoke GUI (`xvfb-run -a` + `python3-tk` no Ubuntu, nativo no Windows) — e publica o resumo percentual no **Job Summary**.
4. **`sonarcloud`:**
   - Autentica automaticamente via **OIDC (Secretless Analysis)** usando `SonarSource/sonarqube-auth-action@b372e2c2930aadfcc4f4399446da1e12772709ad # v1.2.0` e `permissions: { contents: read, id-token: write }` — **sem precisar criar `SONAR_TOKEN` nem secrets no GitHub**.
   - Importa `coverage.xml` produzido pelo `pytest-cov`.
   - Indexacao limpa via `sonar-project.properties`: `sonar.sources=src,scripts`, `sonar.tests=tests`, excluindo da metrica de cobertura apenas adaptadores desktop/OS (`hub/views/`, `hub/components/`, `hub/app.py`, `hub/dpi.py`, `hub/theme.py`, `hub/bootstrap_splash.py`, `packaging/entrypoint.py`, `**/__main__.py`).
5. **Release automatica multi-SO (`.github/workflows/release.yml`):**
   - Disparada por tags semanticas (`v*.*.*`) ou `workflow_dispatch` (com checkout exato da tag em todos os jobs):
     - `validate` (`ubuntu-latest`): lockfile, `sync_deps.py --check`, anti-PII e `pytest -m "not gui"`.
     - `build-windows` (`windows-latest`): compila `--onedir` com `--extra build` (**sem `--extra dev`**), valida `CentralSuporteGDS.exe --self-check`, gera `portable.zip` e instalador **Inno Setup** (`setup.exe`, `PrivilegesRequired=lowest`).
     - `build-linux` (`ubuntu-latest`): compila `--onedir` sem dev, valida `--self-check` sob `xvfb-run -a` e empacota `.tar.gz` com o script `instalar_atalho.sh` (que gera o `.desktop` com caminho absoluto).
     - `publish` (`ubuntu-latest`, único job com `contents: write`, `id-token: write` e `attestations: write`): anexa binários + `source.zip`, gera `SHA256SUMS.txt` unificado, emite **GitHub Artifact Attestation (SLSA/Sigstore)** e publica/atualiza a Release de forma idempotente com as notas de [`CHANGELOG.md`](../CHANGELOG.md).
6. **Build Smoke em PRs (`.github/workflows/build-smoke.yml`):**
   - Roda `build-windows` e `build-linux` (+ `--self-check`) automaticamente **apenas** quando o PR altera `packaging/**`, `pyproject.toml`, `uv.lock`, `src/support_utils/core/os_utils.py` ou os workflows de release, mantendo os demais PRs rápidos.

Para testar o empacotamento localmente:
```bash
uv run --extra build pyinstaller --clean --noconfirm packaging/support_utils.spec
# Windows: .\dist\CentralSuporteGDS\CentralSuporteGDS.exe --self-check
# Linux:   ./dist/CentralSuporteGDS/CentralSuporteGDS --self-check
```

---

## 2. Configuracao no SonarCloud

1. Acesse [https://sonarcloud.io](https://sonarcloud.io) e importe `GDS-UnB/support-utils`.
2. Em **Administration → Analysis Method**:
   - **Desative** *Automatic Analysis* (evita conflito com o GitHub Actions e garante leitura do `coverage.xml`).
   - Selecione **With GitHub Actions** e ative **Enable secretless analysis for GitHub Actions**.
3. Em **Information**, confirme que `sonar.organization=gds-unb` e `sonar.projectKey=GDS-UnB_support-utils` coincidem com [`sonar-project.properties`](../sonar-project.properties).
4. Em **GitHub → Settings → Branches → Add branch protection rule (`main`)**:
   - Ative **Require a pull request before merging**.
   - Marque como obrigatorios os status checks:
     - `Lint, Tipagem, Anti-PII e Seguranca`
     - `Testes (ubuntu-latest / Python 3.12)`
     - `Testes (windows-latest / Python 3.12)`
     - `SonarCloud Code Analysis`
