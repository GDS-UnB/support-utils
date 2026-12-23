# ADR-005: Migracao para Layout PEP 517 `src/support_utils/` e Lockfile Unificado

- **Status:** Aceito
- **Data:** 2026-12-22

## Contexto
Apos a primeira entrega do Hub Grafico, o repositorio ainda apresentava:
1. Mistura de padroes de nomenclatura na raiz (`conversor-pdfToCsv/`, `unificarBDs/`, `modulo-reconciliacao/` vs. `support_core/`, `support_hub/`, `workflows/`).
2. Aninhamento duplo e wrappers redundantes (`pdfToCsv.py`, `unificador_bases.py`, `interactive.py`, `executar_reconciliacao.bat`).
3. Onze pontos de `sys.path.insert(...)` espalhados no codigo.
4. Testes misturados nas mesmas pastas do codigo-fonte, fazendo o SonarCloud classificar 33 arquivos de producao como `UTS` (arquivos de teste) e distorcer cobertura/analise estatica.
5. Ausencia de lockfile versionado (`uv.lock`), gerando alertas `text:S8565` e `githubactions:S8544` no SonarCloud.

## Decisao
1. Adotar o layout padrao PEP 517/621 **`src/support_utils/`** 100% em `snake_case`, com pacotes irmaos limpos (`core`, `pdf_converter`, `unifier`, `reconciler`, `workflows/disciplina_gds`, `hub`) e CLI unificada (`src/support_utils/cli.py`).
2. Centralizar todos os presets/exemplos JSON em `configs/` e todos os testes em `tests/`.
3. Remover os wrappers legados (`pdfToCsv.py`, `unificador_bases.py`, `interactive.py`, `executar_reconciliacao.bat`) mantendo a versao anterior preservada permanentemente na tag **`v0.1.0-legacy`**.
4. Eliminar todos os `sys.path.insert(...)` registrando `<repo_root>/src` via `support_utils.pth` no `core/bootstrap.py` e `PYTHONPATH=src` nos lancadores `executar_suporte.bat`/`.sh`.
5. Adotar `pyproject.toml` + `uv.lock` como fonte unica da verdade de dependencias, derivando automaticamente `requirements.txt` via `scripts/sync_deps.py` (com verificacao automatica `--check` no CI para eliminar risco de dessincronizacao).
6. Configurar `sonar-project.properties` com `sonar.sources=src,scripts`, `sonar.tests=tests` e `sonar.coverage.exclusions` apenas para camadas declarativas de widgets desktop.

## Consequencias
- **Positivas:** indexacao exata no SonarCloud (`src/` = producao, `tests/` = testes), zero `sys.path.insert`, navegacao intuitiva, dependencias reproduziveis em Windows e Linux e CLI unificada (`support-utils`).
- **Negativas:** caminhos antigos da v0.1 deixam de existir na `main`; usuarios que dependam da estrutura antiga tem acesso imediato pela tag `v0.1.0-legacy`.
