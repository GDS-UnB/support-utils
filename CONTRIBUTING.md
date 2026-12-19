# Guia de Contribuicao — `support-utils`

## 1. Setup do ambiente de desenvolvimento

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate  |  Linux/macOS: source .venv/bin/activate
pip install -r requirements-dev.txt
```

## 2. Verificacoes antes de abrir Pull Request

```bash
ruff check .
ruff format --check .
mypy support_core support_hub workflows conversor-pdfToCsv/conversor unificarBDs/unificador modulo-reconciliacao/reconciliador
python scripts/check_pii.py
pytest --cov
```

## 3. Convencoes de Commits Incrementais

Use **Conventional Commits** com commits pequenos e coesos (uma mudanca logica por commit):
- `feat(escopo):` nova funcionalidade
- `fix(escopo):` correcao de bug
- `refactor(escopo):` reestruturacao sem mudanca de comportamento
- `perf(escopo):` melhoria de desempenho
- `test(escopo):` novos testes ou melhorias em fixtures sinteticas
- `docs:` documentacao
- `ci:` pipeline e automacoes

## 4. Diretrizes Obrigatorias
- Nunca versione `dados/`, `.venv/`, planilhas reais ou dados pessoais (`LGPD`).
- Prefira estender via `Protocol` + `Registry` antes de alterar motores existentes.
- Toda nova funcionalidade precisa de testes automatizados com dados 100% sinteticos.
