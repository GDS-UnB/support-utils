# Seguranca e Privacidade (LGPD)

Este repositorio manipula localmente planilhas com potencial presenca de dados pessoais (nomes, matriculas, CPFs, e-mails e notas). Por isso, seguimos a **Lei Geral de Protecao de Dados (Lei nº 13.709/2018)**.

## Regras Obrigatorias

1. **Nunca commite dados reais:** a pasta `dados/` esta bloqueada no `.gitignore`, mas fixtures de teste e exemplos em `.md`/`.json` tambem devem usar **exclusivamente dados sinteticos** (ex.: nomes ficticios, e-mails `@exemplo.local`, matriculas `200000001+` e sequencias `9000000000X`).
2. **Verificacao automatica:** execute `python scripts/check_pii.py` antes de enviar commits. O mesmo check roda obrigatoriamente no GitHub Actions.
3. **Processamento local:** nenhuma ferramenta deste repositorio envia dados para servidores externos.

## Se Dados Sensiveis Forem Commitados por Engano

1. **Nao** faca apenas um novo commit apagando as linhas (elas permanecem acessiveis pelo SHA antigo).
2. Reescreva o historico com `git rebase -i` ou `git filter-repo` removendo completamente os dados.
3. Execute `git reflog expire --expire=now --all && git gc --prune=now --aggressive`.
4. Atualize o remoto com `git push --force-with-lease`.
5. Solicite ao **GitHub Support** (*Removing sensitive data from a repository*) a limpeza de cache dos commits orfaos.
6. Avise colaboradores para ressincronizarem via `git fetch origin && git reset --hard origin/main`.

## Segurança da Cadeia de Suprimentos (CI)

- **Actions fixadas por SHA-1:** todas as GitHub Actions em [`.github/workflows/ci.yml`](.github/workflows/ci.yml) usam o commit SHA completo de 40 caracteres (previne sequestro de tags mutáveis).
- **Lockfile e wheels binários:** o CI instala dependências exclusivamente a partir de `uv.lock` com `uv sync --locked --extra dev --no-build` (sem executar `setup.py` de terceiros) e valida sincronismo com `requirements.txt` via `scripts/sync_deps.py --check`.
- **Auditoria de CVEs:** `scripts/check_audit.py` executa `pip-audit` contra o `requirements.txt` fixo do repositório (falhando o CI para vulnerabilidades corrigíveis e emitindo alerta para CVEs sem patch upstream).
- **Autenticação OIDC sem segredos:** a análise do SonarCloud utiliza Secretless Analysis (OIDC), sem armazenar `SONAR_TOKEN` de longa duração no repositório.
- **Builds standalone em runners efêmeros:** os executáveis oficiais (`setup.exe`, `portable.zip` e `.tar.gz` Linux) são compilados exclusivamente em runners limpos do GitHub Actions com `--extra build` (**sem** ferramentas de dev nem `tests/`), `upx=False` (reduz falsos positivos de antivírus) e validados com `--self-check`.
- **Integridade e proveniência (SLSA):** toda Release publica `SHA256SUMS.txt` unificado e atestação criptográfica gerada por `actions/attest-build-provenance` (verificável via `gh attestation verify <arquivo> --owner GDS-UnB`).
