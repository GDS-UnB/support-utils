# Unificador e Validador de Bases de Dados

## Visão Geral
Este utilitário genérico de linha de comando (CLI) foi desenvolvido para facilitar a unificação de arquivos `.csv` e `.xlsx` em uma única base de dados. Além da simples concatenação, o script realiza validação estrutural das colunas, insere rastreabilidade de origem e permite validações dinâmicas de dados baseadas em Expressões Regulares (Regex) totalmente parametrizáveis via arquivo de configuração (JSON).

## Funcionalidades Implementadas e Critérios Atendidos

1. **União de 1 ou mais arquivos:** O script varre a pasta dinamicamente e lê quantos arquivos forem fornecidos.
2. **Suporte Multi-formato (XLSX e CSV):** Lê automaticamente ambas as extensões.
3. **Orientação a Configuração (Config-driven):** Permite especificar através de um arquivo JSON (ex: `config.json`) configurações como pasta de origem, formato de saída e múltiplas regras de validação.
4. **Validação Dinâmica e Múltipla (Regex):** 
   - É possível configurar a validação para *qualquer* coluna, utilizando chaves de busca ou nome exato e regex específicas.
   - Registros que falham na validação (inconformidades) são automaticamente separados e salvos em um arquivo auxiliar de falhas (fallback).
   - **Rastreabilidade de Falhas:** As linhas inválidas recebem uma coluna `MOTIVO_FALHA`, evidenciando detalhadamente qual regra foi violada e em qual coluna.
5. **Seleção de Saída:** O usuário pode escolher gerar o arquivo resultante em `.csv` ou `.xlsx`.
6. **Rastreabilidade Inteligente (Coluna Origem):** Por padrão, cria uma coluna `ORIGEM` indicando de qual arquivo a linha veio, podendo ser desativada. Caso alguma das bases unificadas já possua a sua própria coluna de origem (e ela seja mapeada para `ORIGEM` no JSON), o script preservará perfeitamente os valores antigos e designará o nome do arquivo atual apenas para as linhas das outras tabelas que vieram sem origem.
7. **Mapeamento de Colunas (De-Para):** Através da opção `column_mapping` no JSON, é possível unificar colunas com nomes diferentes (ex: `NOME COMPLETO` e `NOME`) em uma única coluna padronizada antes da concatenação.
8. **Compatibilidade de Colunas:** Ao iniciar a leitura, assume a estrutura do primeiro arquivo lido como "Referência" e avisa se os arquivos seguintes possuem divergências de estrutura.

---

## Como Utilizar (Passo a Passo)

### 1. Pré-requisitos

Certifique-se de estar com o ambiente Python ativado e instalar os pacotes necessários:
```bash
pip install pandas openpyxl
```

### 2. O Caso-Problema da UnB (Exemplo Completo)

Para resolver o problema específico da Universidade de Brasília (UnB), precisamos garantir que a coluna de matrícula possua exatamente 9 dígitos.

Primeiro, crie um arquivo chamado `config_unb.json` na mesma pasta do script, contendo a seguinte estrutura:

```json
{
  "input_dir": "D:\\Downloads\\Presenca 2026.1\\uniao",
  "output_dir": "minha_pasta_de_saida",
  "output_format": "xlsx",
  "include_origin": true,
  "column_mapping": {
    "NOME": ["NOME COMPLETO", "NOME DO ALUNO"],
    "MATRICULA": ["MATRÍCULA", "Nº DA MATRÍCULA"]
  },
  "validations": [
    {
      "column_keywords": ["MATRICULA", "MATRÍCULA"],
      "regex": "^\\d{9}$",
      "error_message": "A matrícula não segue o padrão exigido de 9 dígitos numéricos."
    }
  ]
}
```

Em seguida, execute o script passando o arquivo de configuração criado:

```bash
python unificador_bases.py --config config_unb.json
```

**O que acontece?** Será criada uma pasta chamada `minha_pasta_de_saida` dentro do seu diretório alvo (definido em `input_dir`, sendo `output` o valor padrão se não informado) com os arquivos:
- `Base_Consolidada_Valida.xlsx` (Contém os dados unificados que passaram pela validação ou que não precisaram ser validados).
- `Inconformidades_Regras.xlsx` (Criado apenas se houverem falhas. Terá uma coluna `MOTIVO_FALHA` no final detalhando o erro que aquela linha causou e por qual regra ela caiu no fallback).

### 3. Detalhamento do Arquivo de Configuração (JSON)

O arquivo de configuração orquestra o comportamento do script. Abaixo, explicamos cada agrupamento (`chave: valor`):

- **`input_dir` (Obrigatório*)**: *String*. O caminho absoluto ou relativo da pasta contendo as planilhas a serem unificadas. 
  *\*Se não for definido no JSON, é obrigatório passá-lo via terminal (`--input_dir`).*
- **`output_dir` (Opcional)**: *String*. Nome da pasta (ou caminho absoluto) onde a base unificada será salva. Se omitido, ele criará automaticamente uma pasta chamada `"output"` dentro do diretório de entrada.
- **`output_format` (Opcional)**: *String*. Define o formato final de salvamento. Aceita `"xlsx"` (padrão) ou `"csv"`.
- **`include_origin` (Opcional)**: *Booleano (`true` ou `false`)*. Se omitido, é considerado `true`. Define se o script aplicará a rastreabilidade (criando ou atualizando a coluna `ORIGEM` com os nomes dos arquivos de onde cada linha veio).
- **`column_mapping` (Opcional)**: *Objeto/Dicionário (De-Para)*. 
  - **Chave (Esquerda)**: O nome **final** e padronizado que você quer que a coluna tenha.
  - **Valor (Direita)**: Uma lista com todas as **variações** ou sinônimos que podem aparecer nas diferentes planilhas. Tudo que for encontrado na direita, vira a chave da esquerda antes mesmo de os arquivos se fundirem. Se omitido, os arquivos são juntados da forma que vierem.
- **`validations` (Opcional)**: *Lista de Objetos*. Define as regras de validação por Regressão Regular (Regex) aplicadas às colunas *após* a etapa de mapeamento. Se houverem regras de validação, os itens devem possuir:
  - **`column` (Opcional)**: *String*. Aplica o regex na coluna de nome **EXATO**. (Recomendado caso use `column_mapping`).
  - **`column_keywords` (Opcional)**: *Lista de Strings*. Busca e aplica a regra na coluna cujo título conter uma dessas palavras.
  *(Atenção: Embora ambos sejam opcionais, cada regra precisa ter pelo menos um dos dois mecanismos acima para encontrar a coluna-alvo).*
  - **`regex` (Obrigatório caso haja validação)**: *String*. Expressão Regular para testar a conformidade dos dados de cada célula.
  - **`error_message` (Opcional)**: *String*. O texto descritivo que preencherá a coluna `MOTIVO_FALHA` quando a linha for invalidada por esta regra.

### 4. Sobrescrevendo a Configuração via CLI
Apesar do arquivo JSON ditar as regras principais, você pode sobrescrever opções da execução via linha de comando. Por exemplo, se quiser renomear a pasta de saída sem mexer no JSON, ou forçar `.csv`:
```bash
python unificador_bases.py --config config_unb.json --output_format csv --output_dir "relatorio_final"
```

### 5. Uso Simples Sem Validações
Se você só deseja juntar arquivos, ignorando regras de Regex e configurações extras, pode simplesmente passar o diretório de entrada direto na CLI sem nenhum arquivo json:
```bash
python unificador_bases.py --input_dir "D:\Downloads\Presença 2026.1\uniao"
```

---

## Arquitetura e Boas Práticas (SOLID & GRASP) Empregadas no Código

Ao refatorar do `.ipynb` para este script `.py` e torná-lo genérico, as seguintes melhorias foram aplicadas:

- **Orientação a Configuração (Versatilidade):** O código agora aceita parâmetros externos via JSON, permitindo escalar e reutilizar para outros domínios de negócio, para além do caso UnB original.
- **Desacoplamento de Hardcode:** Os caminhos dos arquivos e as regras de negócio de validação não estão mais "chumbados" no código. Utilizamos arquivos externos para injeção e definição comportamental.
- **Princípio da Responsabilidade Única (SRP):** Funções bem delimitadas. A leitura (I/O) foi isolada do processamento (validação de array de regras regex) e da escrita.
- **Aberto/Fechado (OCP):** Facilitado a adição de novos motores de leitura sem quebrar a lógica de negócio do loop principal.
- **Tratamento Seguro de Log:** Substituímos prints soltos por um módulo formal de `logging`, que permite rastreabilidade técnica robusta em sistemas automatizados.
