# Sincronizador e Corretor de Bases (Record Linkage)

## Visão Geral
Este script utiliza o conceito de **Record Linkage** (Resolução de Entidades) para corrigir dados de uma tabela "Alvo" (ex: matrículas erradas) usando uma tabela "Gabarito" (fonte da verdade).

O grande diferencial deste script é o sistema de cruzar alunos pelo nome (que frequentemente contêm erros de digitação, abreviações ou formatações distintas) utilizando uma **Abordagem Híbrida (Cascata)** que garante altíssima corretude e reduz o trabalho manual.

## A Abordagem Híbrida (Em Cascata)
Ao executar o script, ele passa por três etapas para tentar encontrar o aluno do Arquivo Alvo dentro do Arquivo Gabarito:

1. **Validação Prévia (Já Preenchido):** Antes de testar qualquer similaridade textual no nome, o script avalia se a coluna alvo a ser modificada já possui uma informação idêntica a algum registro válido do gabarito. Se a informação (ex: Matrícula) já estiver correta, o script pula o registro para ganhar eficiência e não alterar um dado confiável.
2. **Match Exato (após limpeza):** Retira todos os acentos, pontuações, espaços duplos e transforma tudo em maiúsculo. Se os nomes forem idênticos, a matrícula é corrigida imediatamente.
3. **Contenção (Substring):** Para os alunos não encontrados no passo anterior, o script verifica se o nome está *contido* dentro de outro nome (Ex: "JOAO SILVA" contido em "JOAO PEDRO DA SILVA"). Se encontrar **apenas uma** correspondência única e não-ambígua, a matrícula é corrigida.
4. **Fuzzy Matching (Match Aproximado):** Utilizando o algoritmo `rapidfuzz`, o script calcula a distância de edição para erros de digitação (Ex: "Mateus" vs "Mteus"). Se o grau de similaridade for maior que o configurado, ele assume como o mesmo aluno.

O que falhar em todas as etapas acima (ou o que gerar ambiguidade) é separado em um arquivo de "Revisão Manual" para evitar falsos positivos.

## Como Utilizar

### 1. Pré-Requisitos
Certifique-se de ter instalado as dependências (incluindo o motor de similaridade):
```bash
pip install pandas openpyxl rapidfuzz
```

### 2. Configurando o JSON
Crie um arquivo `config_sincronizador.json` na mesma pasta do script:

```json
{
    "target_file": "presenca_com_erros.xlsx",
    "reference_file": "gabarito_oficial.xlsx",
    "join_keys": {
        "target": "NOME DO ALUNO",
        "reference": "NOME COMPLETO"
    },
    "columns_to_update": {
        "MATRICULA": "MATRICULA_CORRETA"
    },
    "fuzzy_matching": true,
    "fuzzy_threshold": 90
}
```

- **`target_file`:** A tabela que possui os erros.
- **`reference_file`:** A tabela gabarito que possui os dados corretos.
- **`join_keys`:** Os nomes das colunas que serão usadas para tentar encontrar a pessoa nas duas tabelas (geralmente o nome).
- **`columns_to_update`:** De-Para do que será atualizado. A chave (esquerda) é a coluna na tabela *Alvo* que vai receber a informação. O valor (direita) é a coluna na tabela *Gabarito* que será sugada. (Pode mapear múltiplas colunas aqui!).
- **`fuzzy_matching`:** `true` para tentar corrigir erros de digitação.
- **`fuzzy_threshold`:** Nível de exigência para a similaridade (De 0 a 100). Uma pontuação de **90** é flexível; utilizar **95** aumenta substancialmente a confiabilidade, equiparando-se à segurança do Substring, deixando passar apenas erros minúsculos de digitação.

### 3. Executando o Script
Execute no terminal:
```bash
python sincronizador_bases.py --config config_sincronizador.json
```

O script criará uma pasta chamada `sincronizacao_output` contendo:
- **`Base_Consolidada_com_Auditoria.xlsx`**: A sua base alvo inteira, com as matrículas corrigidas, contendo no final três colunas extras: Qual método foi usado (`Já Preenchido (Gabarito)`, `Exato`, `Substring` ou `Fuzzy`), a Confiança (`0` a `100`), e com qual nome ele casou lá no Gabarito.
- **`Conflitos_Revisao_Manual.xlsx`**: Apenas as linhas que o algoritmo não teve confiança suficiente para corrigir sozinho, para que você decida manualmente.

### 4. Importante: Tratamento de Tipos e Proteção (Pandas)
Para proteger a integridade de dados estritamente estruturais (como Matrículas Numéricas e IDs):
- **Carga em Texto Puro**: Todos os dados são extraídos do Excel/CSV forçadamente como texto (`dtype=str`). Isso evita que o Pandas transforme matrículas do tipo `12345` em `12345.0` só por existirem linhas em branco na planilha.
- **Limpeza Profunda**: A função interna de limpeza (`clean_col_value`) faz uma dupla verificação para remover quaisquer resquícios acidentais de casas decimais nulas (`.0`), garantindo que as avaliações de "Já Preenchido" e de inserção de colunas sejam à prova de falhas de tipagem.
