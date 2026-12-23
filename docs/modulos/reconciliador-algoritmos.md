# Arquitetura, Princípios SOLID, Padrões de Projeto e Algoritmos

Este documento descreve a arquitetura interna do pacote `support_utils.reconciler`, os princípios **SOLID** e padrões **GoF / multi-paradigma** aplicados, e o funcionamento e justificativa técnica de **cada algoritmo** utilizado no motor genérico de reconciliação.

---

## 1. Visão Geral e Mapa de Módulos

O módulo foi projetado para ser **agnóstico a domínio** — isto é, reconcilia qualquer par de bases tabulares (`base_principal` × `base_candidata`, com `base_referencia_oficial` opcional) através de um pacote coeso ([`src/support_utils/reconciler/`](../../src/support_utils/reconciler/__init__.py)) e uma fachada CLI ([`facade.py`](../../src/support_utils/reconciler/facade.py)):

```
src/support_utils/reconciler/
├── __init__.py       # API pública do pacote
├── facade.py         # Entry point CLI (`python -m support_utils reconciliar`) + ReconciliationFacade
├── models.py         # Value Objects imutáveis (TargetRecord, CandidateRecord, etc.)
├── normalizers.py    # Funções puras de texto, dígitos, bigramas, distância e StringSimilarityBackend
├── readers.py        # Leitores tabulares (via support_utils.core.io) e migração de config
├── rules.py          # Regras R0–R9 (Strategy + Chain + Registry OCP)
├── engine.py         # CandidateBlocker + Motor em duas passadas (DIP)
├── applier.py        # ReviewDecisionApplier (aplicação de aprovações sobre tabela base)
└── exporters.py      # Exportadores Excel/JSON (reutilizando StyledExcelWriter)
```

> Configs e exemplos ficam em `configs/reconciler/`, testes em `tests/test_reconciler.py`, e o fluxo interativo gráfico foi unificado no Hub (`executar_suporte.bat` / `.sh`).

### Fluxo de dados (Pipeline)

```mermaid
flowchart TD
    A["configs/reconciler/*.json / Hub GUI / CLI"] --> B["ReconciliationFacade"]
    B --> C["TabularReaderFactory (.csv / .xlsx)"]
    C --> D["ReconciliationEngine"]
    D --> E["ReferenceIndexBuilder (Referência Oficial Opcional)"]
    D --> F["CandidateRecordsLoader (Ativos vs Inativos)"]
    F --> G["CandidateBlocker (MultiKeyBlocker / FullScanBlocker)"]
    E --> H["MatchContext"]
    G --> I["Passada 1: RulePipeline (R0 a R9)"]
    H --> I
    I --> J["Confirmados_Alta_Confianca + claimed_active_indices"]
    I --> K["Auditoria_Todas_Evidencias"]
    J --> L["Passada 2: Filtro de candidatos já reivindicados"]
    L --> M["Revisao_Manual"]
    L --> N["DefaultInactiveRecordMatcher -> Sem_Correspondencia"]
    J --> O["ExporterFactory (.xlsx / .json)"]
    K --> O
    M --> O
    N --> O
```

---

## 2. Princípios SOLID Aplicados

### S — Single Responsibility Principle (Responsabilidade Única)
Cada submódulo possui uma única razão para mudar:
- [models.py](../../src/support_utils/reconciler/models.py): apenas Value Objects imutáveis e consultas de índice.
- [normalizers.py](../../src/support_utils/reconciler/normalizers.py): apenas transformações puras sem I/O ou estado.
- [readers.py](../../src/support_utils/reconciler/readers.py): apenas leitura tabular, resolução de caminhos, aliases e migração de config.
- [rules.py](../../src/support_utils/reconciler/rules.py): apenas regras `R0`–`R9` e busca em inativos.
- [engine.py](../../src/support_utils/reconciler/engine.py): apenas indexação (`CandidateBlocker`), execução em duas passadas e consolidação.
- [applier.py](../../src/support_utils/reconciler/applier.py): apenas aplicação auditada de aprovações sobre uma tabela base.
- [exporters.py](../../src/support_utils/reconciler/exporters.py): apenas formatação e escrita em `.xlsx` / `.json` (delegando estilos para `support_utils.core.io`).

### O — Open/Closed Principle (Aberto para Extensão, Fechado para Modificação)
Novos comportamentos são plugados por composição e registro, sem alterar `engine.py` ou `ReconciliationFacade`:
- **Novas Regras (`RuleRegistry` + `MatchRule`):**

```python
from support_utils.reconciler import (
    CandidateRecord,
    MatchContext,
    MatchEvaluation,
    ReconciliationEngine,
    TargetRecord,
    create_default_registry,
)


class CustomExternalIdRule:
    name = "R10_ID_EXTERNO_CUSTOM"
    priority = 25
    allow_reference_collision = False

    def evaluate(
        self, target: TargetRecord, candidate: CandidateRecord, ctx: MatchContext
    ) -> MatchEvaluation | None:
        if candidate.extra_dict().get("codigo_externo") == target.identifier:
            return MatchEvaluation(
                rule=self.name,
                confidence=96.0,
                tier="ALTA",
                situacao="IDENTIFICADOR_DIVERGENTE_RECUPERADO",
                explanation="Casamento por código externo customizado.",
            )
        return None


registry = create_default_registry().register(CustomExternalIdRule())
engine = ReconciliationEngine(rule_pipeline=registry.build_pipeline())
```

- **Novos Leitores e Exportadores:** `TabularReaderFactory.register(".tsv", ...)` e `ExporterFactory.register(".parquet", ...)`.
- **Novos Blockers:** qualquer objeto que implemente `CandidateBlocker` (`build`, `get_candidates`) pode ser injetado no `ReconciliationEngine`.

### L — Liskov Substitution Principle (Substituição de Liskov)
- Toda `MatchRule` retorna `MatchEvaluation | None` e nunca altera `TargetRecord`, `CandidateRecord` ou `MatchContext` (`frozen=True`).
- A guarda anti-colisão fica centralizada no `RulePipeline`, garantindo que qualquer regra com `allow_reference_collision = False` respeite a invariante automaticamente.
- `FullScanBlocker` e `MultiKeyBlocker` implementam o mesmo contrato `CandidateBlocker` e produzem resultados equivalentes para o conjunto padrão `R0`–`R9`.

### I — Interface Segregation Principle (Segregação de Interfaces)
Contratos via `typing.Protocol` com métodos únicos ou mínimos:
- `MatchRule` (`evaluate`), `InactiveRecordMatcher` (`find_match`), `CandidateBlocker` (`build`, `get_candidates`), `TabularReader` (`read`) e `ReportExporter` (`export`).

### D — Dependency Inversion Principle (Inversão de Dependência)
- `ReconciliationEngine` depende das abstrações `RulePipeline`, `InactiveRecordMatcher` e `CandidateBlocker` injetadas no construtor.
- Quando um `rule_pipeline` customizado é injetado sem especificar `blocker`, o motor seleciona automaticamente `FullScanBlocker` para que regras arbitrárias não dependam de chaves do `MultiKeyBlocker`.
- `ReconciliationFacade` recebe `TabularReaderFactory`, `ReconciliationEngine` e `ExporterFactory` por injeção.

---

## 3. Padrões de Projeto (GoF e Multi-Paradigma)

| Padrão | Onde aparece | Problema que resolve |
| --- | --- | --- |
| **Strategy** | `MatchRule`, `CandidateBlocker`, `InactiveRecordMatcher`, `TabularReader`, `ReportExporter` | Substitui algoritmos de matching, indexação/blocking, leitura e exportação sem `if/elif` rígidos. |
| **Chain of Responsibility** | `RulePipeline` em [rules.py](../../src/support_utils/reconciler/rules.py) | Avalia regras em ordem crescente de `priority` com curto-circuito no primeiro match e guarda anti-colisão central. |
| **Factory Method + Registry** | `TabularReaderFactory`, `ExporterFactory`, `RuleRegistry` | Resolve e cria estratégias dinamicamente por extensão de arquivo ou catálogo de regras. |
| **Facade** | `ReconciliationFacade` em [facade.py](../../src/support_utils/reconciler/facade.py) | Simplifica o uso via CLI unificada e Hub Gráfico escondendo a orquestração interna. |
| **Value Object (Imutabilidade)** | `TargetRecord`, `CandidateRecord`, `MatchEvaluation` em [models.py](../../src/support_utils/reconciler/models.py) | Garante segurança entre passadas e uso consistente em conjuntos/dicionários. |
| **Funções Puras (Funcional)** | [normalizers.py](../../src/support_utils/reconciler/normalizers.py) | Transformações determinísticas sem efeitos colaterais, altamente testáveis. |

---

## 4. Algoritmos Utilizados e Justificativa Técnica

### 4.1. Normalização Unicode NFD e remoção de diacríticos (`strip_accents`, `normalize_name`)
- **Como funciona:** Decompõe caracteres acentuados via Unicode **NFD** e descarta marcas de acentuação (`Mn`), convertendo para maiúsculas e colapsando pontuações/espaços.
- **Por que:** Sistemas acadêmicos exportam nomes sem acento em caixa alta (`JOAO VITOR`), enquanto formulários e apps preservam acentuação e espaços extras (`João Vítor `).

### 4.2. Tokenização sem preposições (`significant_tokens`)
- **Como funciona:** Divide o nome normalizado e remove partículas (`DE`, `DA`, `DO`, `DOS`, `DAS`, `E`).
- **Por que:** Evita falhas quando conectivos são omitidos ou alterados entre sistemas (`CLARA FERREIRA NASCIMENTO` vs `Clara Ferreira Do Nascimento`).

### 4.3. Preservação de tipos como texto (`dtype=str`) e `clean_digits`
- **Como funciona:** Força leitura textual em CSV e XLSX, remove sufixos `.0` herdados do Excel e extrai `\d`.
- **Por que:** Preserva zeros à esquerda em CPFs e matrículas (`90000000001`) e impede notação científica.

### 4.4. Detecção heurística de encoding e delimitador (`CsvTabularReader`)
- **Como funciona:** Testa em ordem `utf-8-sig → cp1252 → latin-1`, identificando `,`, `;` ou `\t` via `csv.Sniffer` (com fallback por contagem de separadores na primeira linha).
- **Por que:** Exportações web usam UTF-8 + `,`, enquanto planilhas salvas no Excel PT-BR usam Windows-1252 (`cp1252`) / `latin-1` + `;`.

### 4.5. Blocking sem perda por Multi-Chave e Bigramas (`MultiKeyBlocker`)
- **Como funciona:** Antes de rodar as regras `R0`–`R9`, indexa os candidatos em 4 tabelas hash:
  1. `identifier` exato (`_by_id`) — cobre `R1` e `R2` (candidato dentro do e-mail principal).
  2. `email_low` exato (`_by_email`) — cobre `R0`.
  3. Sequências numéricas `>= 5` dígitos no e-mail candidato (`_by_email_digits`) — cobre `R2` (ID principal dentro do e-mail candidato).
  4. **Bigramas (2-gramas) do `first_token`** (`_by_first_bigram`) — cobre `R3`–`R9`.
- **Por que (e prova de ausência de falsos negativos):** Em cruzamentos grandes (ex.: 4.160 × 5.022 registros = ~20,8 milhões de pares), uma busca quadrática seria lenta. Todas as regras `R3`–`R9` exigem que o primeiro token tenha igualdade ou `fuzz.ratio >= 78` (com comprimento `>= 4`). Pelo **Princípio da Casa dos Pombos**, strings com comprimento `>= 4` e `fuzz.ratio >= 78%` compartilham obrigatoriamente ao menos um bigrama de 2 caracteres (para `L <= 3`, exige-se igualdade exata, compartilhando todos os bigramas). Assim, o `MultiKeyBlocker` reduz as comparações em ~100x **sem perder nenhum match válido**.

### 4.6. Índice Anti-Colisão em $O(1)$ (`ReferenceIndex`)
- **Como funciona:** Quando uma `base_referencia_oficial` separada é informada, indexa IDs oficiais, contagem de nomes completos (homônimos) e unicidade de `(primeiro_nome, sobrenome)`.
- **Por que:** Impede que contas órfãs/parciais cuja matrícula pertence a **outro** titular oficial sejam roubadas por coincidência parcial de nome (ex.: `"Camila Oliveira"` / `200000102` vs `"CAMILA ROCHA OLIVEIRA"`). Quando a própria `base_candidata` já é a lista oficial (ex.: Letramento × Lista Oficial), deixa-se `base_referencia_oficial` vazia para não bloquear correções de IDs digitados errados na base principal.

### 4.7. Busca de identificador isolado no e-mail (`email_contains_identifier`)
- **Como funciona:** Lookaround negativo `(?<!\d){id}(?!\d)` bidirecional (ID principal no e-mail candidato e vice-versa), com comprimento mínimo de 5 dígitos.
- **Por que:** Recupera alunos que preencheram CPF ou deixaram o ID vazio mas usam e-mail institucional `MATRICULA@aluno.unb.br`.

### 4.8. Distância de Damerau-Levenshtein e `StringSimilarityBackend`
- **Como funciona:** Calcula edições mínimas considerando inserção, deleção, substituição e **transposição adjacente** por meio do protocolo `StringSimilarityBackend` (implementação padrão via `RapidFuzzBackend`, substituível via `set_default_similarity_backend`).
- **Por que (vs Hamming e Levenshtein):** Erros humanos comuns como inverter dois dígitos (`200012345` vs `200012354`) têm custo 1 em Damerau-Levenshtein (contra 2 no Levenshtein clássico), e inversões de prefixo (`205000123` vs `200050123`) ficam dentro da distância 2.

### 4.9. Compatibilidade sem conflito (`names_compatible_no_conflict`) e `token_sort_ratio`
- **Como funciona:** Define dinamicamente `full_rec` (mais tokens) e `short_rec` (menos tokens), exigindo que todo token do lado menor case com o lado maior (`token_matches >= 85`, delegando ao `StringSimilarityBackend`). Em `R8`, usa `token_sort_ratio` com verificação do primeiro nome (`>= 78`) e de metade dos sobrenomes (`>= 82`).
- **Por que (vs `fuzz.WRatio`):** `WRatio` infla substrings curtas via `partial_ratio`, gerando falsos positivos com sobrenomes distintos.

### 4.10. Corroboração cruzada Nome + E-mail com filtro de sobrenomes genéricos (`R5` e `R9`)
- **Como funciona:** Calcula `new_surnames_from_email = surnames_in_email - surnames_in_name` e exige ao menos um sobrenome não genérico (fora de `GENERIC_SURNAMES`), dois novos sobrenomes no e-mail ou cobertura total dos sobrenomes.
- **Por que:** Evita falsos positivos onde um segundo prenome composto somado a um sobrenome genérico no e-mail (ex.: `CLARA BEATRIZ SILVA FONTES` vs `Clara Beatriz` / `beatrizdasilvaficticio@exemplo.local`) enganaria a contagem simples de tokens.

### 4.11. Consolidação em Duas Passadas (`ReconciliationEngine.reconcile`)
- **Como funciona:** Na **Passada 1**, registra toda evidência em `Auditoria_Todas_Evidencias` e reivindica em `claimed_active_indices` os candidatos escolhidos com Alta Confiança. Na **Passada 2**, remove candidatos já reivindicados antes de montar `Revisao_Manual`, e consulta `DefaultInactiveRecordMatcher` (indexado em $O(1)$ por ID, e-mail, dígitos no e-mail e tokens de nome) nos inativos apenas para quem ficou sem match.
- **Por que:** Impede que um registro já atribuído com certeza a um titular apareça como ruído na fila de revisão manual de outro homônimo parcial, além de preservar múltiplas contas da mesma pessoa sem `drop_duplicates(keep='first')`.

---

## 5. Resumo das 10 Regras (`R0`–`R9`)

| Ordem | Regra | Tier / Camada | Confiança | Anti-Colisão | Sinais Combinados |
| --- | --- | --- | --- | --- | --- |
| 5 | `R0_EMAIL_EXATO` | Alta (ou Revisão se colidir) | 99.5 (89) | Sinaliza colisão | `email_low` idêntico e não vazio |
| 10 | `R1_IDENTIFICADOR_EXATO` | Alta | 100 | N/A (mesmo ID) | `identifier` idêntico |
| 20 | `R2_IDENTIFICADOR_NO_EMAIL` | Alta (ou Revisão se colidir) | 99 (89) | Sinaliza colisão | ID isolado no e-mail (bidirecional) |
| 30 | `R3_NOME_COMPLETO_EXATO` | Alta (ou Revisão se homônimo) | 97 (86) | Obrigatória | Tokens normalizados idênticos (≥ 2 palavras) |
| 40 | `R4_IDENTIFICADOR_PROXIMO_COM_NOME_OU_EMAIL` | Alta | 94–95 | Obrigatória | Damerau-Levenshtein ≤ 2 + 1º nome + sobrenome |
| 50 | `R5_NOME_PARCIAL_CORROBORADO_PELO_EMAIL` / `_INSTITUCIONAL` | Alta | 92–93 | Obrigatória | 1º nome + ≥ 2 sobrenomes (novo não genérico no e-mail) ou domínio institucional único |
| 60 | `R6_NOME_PARCIAL_FORTE_SEM_CONFLITO` | Revisão Manual | 88 | Obrigatória | ≥ 3 tokens distintos compatíveis sem conflito |
| 70 | `R7_IDENTIFICADOR_1_DIGITO_COM_PRIMEIRO_NOME` | Revisão Manual | 85 | Obrigatória | Damerau-Levenshtein == 1 + 1º nome |
| 80 | `R8_FUZZY_NOME_COMPLETO` | Revisão Manual | ≥ 85 | Obrigatória | `token_sort_ratio` ≥ limiar + 1º nome + ≥ 50% sobrenomes |
| 90 | `R9_NOME_PARCIAL_COM_SOBRENOME_NO_EMAIL` | Revisão Manual | 80 | Obrigatória | 1º nome + 1 sobrenome inédito não genérico no e-mail |
