# Guia de Contribuicao — `support-utils`

## 1. Setup do ambiente de desenvolvimento

O projeto usa **`pyproject.toml` + `uv.lock`** como fonte unica da verdade para dependencias (e `requirements.txt` e derivado automaticamente para o bootstrap local do usuario final).

```bash
# Opcao recomendada (reproduz exatamente as versoes travadas no uv.lock):
uv sync --locked --extra dev --no-build
# Windows: .venv\Scripts\activate  |  Linux/macOS: source .venv/bin/activate
```

Ou usando `pip` tradicional (ambiente runtime basico):

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate  |  Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
pip install -e ".[dev]"
```

### Atualizando dependencias (sem dessincronizar `requirements.txt`)

Nunca edite `requirements.txt` manualmente. Sempre altere `pyproject.toml` e regenere:

```bash
uv lock
python scripts/sync_deps.py
```

O CI falha automaticamente se `uv.lock` ou `requirements.txt` ficarem dessincronizados.

## 2. Verificacoes antes de abrir Pull Request

```bash
uv lock --check
python scripts/sync_deps.py --check
ruff check .
ruff format --check .
mypy src scripts
python scripts/check_pii.py
python scripts/check_audit.py
PYTHONPATH=src pytest --cov=src/support_utils --cov=scripts --cov-report=term-missing
```

## 3. CLI Unificada

Com `PYTHONPATH=src` (ou apos `pip install -e .`), todos os modulos ficam disponiveis em um unico comando:

```bash
python -m support_utils --help
python -m support_utils pdf --input <arquivo_ou_pasta.pdf>
python -m support_utils unificar --input-dir <pasta>
python -m support_utils reconciliar --config configs/reconciler/default.json
python -m support_utils gds --input <notas.csv> --preview-only
```

## 4. Convencoes de Commits Incrementais

Use **Conventional Commits** com commits pequenos e coesos (uma mudanca logica por commit):
- `feat(escopo):` nova funcionalidade
- `fix(escopo):` correcao de bug
- `refactor(escopo):` reestruturacao sem mudanca de comportamento
- `perf(escopo):` melhoria de desempenho
- `test(escopo):` novos testes ou melhorias em fixtures sinteticas
- `docs:` documentacao
- `ci:` pipeline e automacoes

## 5. Diretrizes Obrigatorias
- Nunca versione `dados/`, `.venv/`, planilhas reais ou dados pessoais (`LGPD`).
- Prefira estender via `Protocol` + `Registry` antes de alterar motores existentes.
- Toda nova funcionalidade precisa de testes automatizados em `tests/` com dados 100% sinteticos.
- Mantenha todo o codigo de producao dentro de `src/support_utils/` em `snake_case` e evite `sys.path.insert` ou `assert` em codigo de producao.
