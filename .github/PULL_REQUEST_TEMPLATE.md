## Resumo
Descreva de forma objetiva o que mudou e por quê.

## Tipo de mudança
- [ ] `feat`: nova funcionalidade
- [ ] `fix`: correção de bug
- [ ] `refactor`: refatoração sem mudança de comportamento
- [ ] `perf`: melhoria de desempenho
- [ ] `test`: novos testes (unitário / integração / E2E / GUI)
- [ ] `docs`: documentação ou ADR
- [ ] `ci` / `chore`: pipeline, dependências ou release

## Checklist de qualidade
- [ ] Se `pyproject.toml` mudou, rodei `uv lock` + `python scripts/sync_deps.py` (`--check` verde)
- [ ] `ruff check .` e `ruff format --check .` passaram
- [ ] `mypy src scripts` passou sem erros
- [ ] `python scripts/check_pii.py` passou (apenas dados 100% sintéticos — LGPD)
- [ ] `pytest` passou (incluindo novos testes para o comportamento alterado)
- [ ] Documentação e/ou ADR em `docs/` atualizados quando aplicável
