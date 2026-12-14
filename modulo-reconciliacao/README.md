# Reconciliador Multi-Sinal de Bases

Esta ferramenta ajuda a equipe de suporte a **cruzar e conciliar duas planilhas de pessoas/registros** quando o identificador (matrícula, CPF, código) está errado, faltando ou trocado — usando **e-mail, identificador, nome normalizado e, opcionalmente, uma lista oficial anti-colisão**.

Pode ser usada em vários cenários:
- **Fechamento de turma (SR × Notas do App):** recuperar notas de alunos que digitaram CPF, erraram dígitos da matrícula ou usaram e-mail institucional.
- **Presença em eventos / Letramento × Lista Oficial:** corrigir matrículas e nomes digitados em formulários/listas antes de consolidar a presença.
- **Qualquer cruzamento de cadastros** entre formulários, planilhas de certificados ou bases exportadas.

---

## Modo mais fácil de usar (sem digitar comandos)

1. Dê um **duplo clique** no arquivo [`executar_reconciliacao.bat`](executar_reconciliacao.bat).
2. Escolha uma opção:
   - **Opção 1:** Executa usando o arquivo `config_reconciliacao.json`.
   - **Opção 2:** Abre janelas do Windows para você escolher as planilhas clicando (Base Principal, Base Candidata, Lista Oficial opcional e Pasta de Saída).
3. Ao final, a ferramenta gera um relatório Excel organizado e pergunta se você deseja abri-lo.

---

## Exemplos prontos em `exemplos_config/`

Já deixamos dois modelos configurados na pasta [`exemplos_config/`](exemplos_config):

1. **[`config_sr_notas_app.json`](exemplos_config/config_sr_notas_app.json):** cruza alunos com SR contra exportação do Metabase (filtrando apenas contas com atividade e usando a lista oficial para evitar falsos positivos).
2. **[`config_letramento_presenca.json`](exemplos_config/config_letramento_presenca.json):** cruza uma lista de presença/letramento diretamente contra a lista oficial de matriculados (sem coluna de nota nem e-mail).

Para rodar um exemplo pelo terminal:

```powershell
..\.venv\Scripts\python.exe reconciliar.py --config exemplos_config\config_letramento_presenca.json
```

---

## Como configurar para uma nova planilha (`config_reconciliacao.json`)

Abra [`config_reconciliacao.json`](config_reconciliacao.json) no Bloco de Notas e ajuste a seção `"arquivos"`:

- **`base_principal`**: planilha de partida que você quer conciliar ou corrigir.
- **`base_candidata`**: planilha onde o sistema vai procurar o registro correspondente.
- **`base_referencia_oficial`**: *(opcional)* lista oficial de matriculados para impedir que uma conta com matrícula de outro aluno matriculado seja associada por engano. **Dica:** deixe vazio (`""`) quando a própria `base_candidata` já for a lista oficial!
- **`pasta_saida`**: pasta onde o relatório será salvo.
- **`nome_relatorio`**: nome do arquivo de saída (`.xlsx` ou `.json`).

Na seção `"colunas"`:
- Deixe `""` para detecção automática pelos nomes mais comuns.
- Use `"principal_extras": ["*"]` ou `"candidata_extras": ["*"]` se quiser carregar automaticamente todas as demais colunas no relatório final.

Na seção `"opcoes"`:
- **`filtrar_candidatos_ativos`**: marque `true` quando quiser priorizar apenas quem tem pontuação/atividade na base candidata (ex.: notas do app) e separar o resto em `inativos`; marque `false` para listas de presença/cadastros simples.

---

## Como ler o relatório Excel gerado

O arquivo `.xlsx` possui **5 abas**:

1. **`Resumo`**: totais gerais do cruzamento e guia rápido das abas.
2. **`Confirmados_Alta_Confianca`**:
   - **Verde (`IDENTIFICADOR_DIVERGENTE_RECUPERADO`):** correspondência confirmada por múltiplos sinais mesmo com ID errado/vazio/CPF.
   - **Azul (`IDENTIFICADOR_JA_CORRETO`):** o identificador já coincidia exatamente entre as duas bases.
   - A coluna `EXPLICACAO_HUMANA` detalha o motivo da associação.
3. **`Revisao_Manual`**: casos ambíguos (ex.: apenas primeiro nome com erro de 1 dígito, homônimo ou nome parcial). Confira e preencha a coluna amarela **`DECISAO_EQUIPE (APROVAR / REJEITAR)`**.
4. **`Sem_Correspondencia`**: registros sem par encontrado (e, quando aplicável, informa se havia um registro inativo/zerado associado).
5. **`Auditoria_Todas_Evidencias`**: log completo de todos os pares candidatos avaliados (útil quando uma pessoa tem múltiplos cadastros).

---

## Documentação técnica (para desenvolvedores)

Para detalhes sobre a arquitetura modular (SOLID + padrões GoF), os algoritmos utilizados (`MultiKeyBlocker` com bigramas, Damerau-Levenshtein, normalização NFD, anti-colisão, duas passadas) e como estender o motor com novas regras, leitores ou exportadores, consulte [ARQUITETURA_E_ALGORITMOS.md](ARQUITETURA_E_ALGORITMOS.md).
