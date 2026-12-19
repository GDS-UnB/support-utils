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
