# Unificador de Planilhas (UNION estilo PowerBI)

Esta ferramenta junta **varias planilhas `.csv` ou `.xlsx` em uma unica tabela** (uma embaixo da outra), ideal para consolidar listas de eventos de um semestre inteiro em um unico arquivo para o **PowerBI**.

## Modo mais facil de usar (sem digitar comandos)

1. Na pasta principal do repositorio, de um **duplo clique** em **`executar_suporte.bat`** (Windows) ou **`executar_suporte.sh`** (Linux/macOS).
2. Clique em **Juntar Planilhas (UNION)**.
3. Selecione os arquivos desejados (ex.: os 10 CSVs de eventos).
4. Para cada arquivo, escolha **quais colunas vao entrar e em qual ordem** (1a com 1a, 2a com 2a, etc.). Voce pode clicar em **Auto-alinhar colunas parecidas** para acelerar.
5. Defina o **nome final** de cada coluna (escolhendo um dos nomes existentes ou digitando um nome novo).
6. Se quiser, escolha uma conferencia pronta (ex.: *Matricula UnB — 9 digitos*) e clique em **Unificar**.

## Abas geradas no arquivo Excel

- **`Resumo`**: totais de arquivos, linhas validas, inconformidades e duplicatas.
- **`Base_Consolidada_Valida`**: todos os dados prontos para uso no PowerBI.
- **`Inconformidades_Regras`**: linhas que nao passaram na conferencia (com a coluna `MOTIVO_FALHA` em destaque).
- **`Duplicados_Removidos`**: exibida somente se voce ativar remocao de duplicatas.
- **`Auditoria_Arquivos`**: mostra quantas linhas vieram de cada arquivo e se houve erro.

Para detalhes tecnicos e contratos de extensao, consulte [`docs/modulos/unificador-bds.md`](../docs/modulos/unificador-bds.md).
