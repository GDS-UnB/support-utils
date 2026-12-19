# Guia de CI (GitHub Actions) e Ativacao do SonarCloud

Este guia explica como o pipeline de integracao continua (`.github/workflows/ci.yml`) funciona e o passo a passo completo para ativar o **SonarCloud** no repositorio `GDS-UnB/support-utils`.

---

## 1. Como o CI funciona hoje

Mesmo enquanto o repositorio estiver **privado**, o workflow `.github/workflows/ci.yml` ja executa automaticamente em cada `push` ou `pull_request` para `main`:

1. **`quality-and-security` (Ubuntu, Python 3.12):**
   - `ruff check .` e `ruff format --check .` (lint e formatacao).
   - `mypy` (checagem estatica de tipos).
   - `python scripts/check_pii.py` (bloqueia e-mails pessoais e CPFs validos fora de fixtures sinteticas).
   - `pip-audit -r requirements.txt` (verifica vulnerabilidades conhecidas em dependencias).
2. **`tests` (Windows e Ubuntu × Python 3.10 e 3.12):**
   - Executa `pytest` com `pytest-cov`, gera `coverage.xml` e publica o resumo percentual no **Job Summary** da execucao no GitHub Actions.
3. **`sonarcloud`:**
   - Executa somente quando a variavel de repositorio `ENABLE_SONARCLOUD` for igual a `true`, evitando falhas enquanto o projeto estiver privado.

---

## 2. Passo a Passo para Ativar o SonarCloud (Plano Gratuito)

### Pre-requisito obrigatorio (LGPD)
Antes de tornar o repositorio publico:
1. Confirme que o historico reescrito sem dados pessoais ja foi enviado (`git push --force-with-lease origin main`).
2. Abra um ticket no **GitHub Support** (*Removing sensitive data from a repository*) solicitando a purga de cache do antigo commit `8bea07017334a03293dd87210a6170293afadb5d`.
3. Rode localmente `python scripts/check_pii.py` e confirme saida `OK [anti-PII]`.

### Passo 1 — Alterar visibilidade do repositorio para Public
1. Acesse `https://github.com/GDS-UnB/support-utils/settings`.
2. Role ate **Danger Zone** → **Change repository visibility** → **Public**.

### Passo 2 — Criar o projeto no SonarCloud
1. Acesse [https://sonarcloud.io](https://sonarcloud.io) e clique em **Log in with GitHub**.
2. Use uma conta com permissao de **administrador** na organizacao `GDS-UnB`.
3. Clique em **`+` → Analyze new project** → importe a organizacao **`GDS-UnB`** (pode conceder acesso somente ao repositorio `support-utils`).
4. Selecione **`support-utils`** e clique em **Set Up**.

### Passo 3 — Desabilitar *Automatic Analysis* (obrigatorio!)
1. No projeto no SonarCloud, abra **Administration → Analysis Method**.
2. **Desative** a opcao *Automatic Analysis*.
3. Selecione **With GitHub Actions**.

> **Por que isso e obrigatorio?** Se *Automatic Analysis* ficar ligado, ele conflita com o job do GitHub Actions e ignora o arquivo `coverage.xml` gerado pelo `pytest`.

### Passo 4 — Copiar o `SONAR_TOKEN`
1. Copie o token exibido no assistente **With GitHub Actions** (ou gere manualmente em **My Account → Security → Generate Tokens**, tipo *Project Analysis Token*).

### Passo 5 — Configurar Secret e Variable no GitHub
No GitHub, acesse `GDS-UnB/support-utils → Settings → Secrets and variables → Actions`:
1. Na aba **Secrets**, clique em **New repository secret**:
   - **Name:** `SONAR_TOKEN`
   - **Secret:** *(cole o token copiado)*
2. Na aba **Variables**, clique em **New repository variable**:
   - **Name:** `ENABLE_SONARCLOUD`
   - **Value:** `true`

### Passo 6 — Conferir chaves em `sonar-project.properties`
No SonarCloud, abra **Information** na barra lateral do projeto e confirme que `sonar.organization` e `sonar.projectKey` no arquivo [`sonar-project.properties`](../sonar-project.properties) correspondem exatamente ao exibido.

### Passo 7 — Proteger a branch `main`
No GitHub, acesse **Settings → Branches → Add branch protection rule** para `main`:
- Ative **Require a pull request before merging**.
- Ative **Require status checks to pass before merging** e marque:
  - `Lint, Tipagem, Anti-PII e Seguranca`
  - `Testes (ubuntu-latest / Python 3.12)`
  - `Testes (windows-latest / Python 3.12)`
  - `SonarCloud Code Analysis`

### Passo 8 — Validar com um Pull Request
Abra um PR pequeno (por exemplo, ajuste de documentacao) e confirme:
- Todos os checks do GitHub Actions verdes.
- Comentario automatico do bot do SonarCloud no PR com o status do **Quality Gate** (*Clean as You Code*: 0 bugs/vulnerabilidades novos, ≥80% de cobertura em codigo novo, ≤3% de duplicacao).
