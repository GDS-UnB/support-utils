# ADR-007: Alinhamento Híbrido Multi-Sinal (`ColumnAligner`) no Unificador

- **Status:** Aceita
- **Data:** 2026-12-28

## Contexto
O auto-alinhamento anterior de colunas no módulo `unifier/` usava uma lista *hard-coded* de grupos de sinônimos (`COMMON_SYNONYM_GROUPS` em `schema.py`). Essa abordagem:
1. Violava o princípio Aberto/Fechado (OCP), exigindo alterar código-fonte para cada nova abreviação (ex.: `"Mat."`, `"Dt. Nasc."`, `"Qtd. Quiz"`).
2. Não protegia contra falsos positivos semânticos — por exemplo, `"Mat."` pode significar tanto `"Matrícula"` (código numérico) quanto `"Matéria"` (texto de disciplina).
3. Não utilizava os dados reais já carregados em amostra pelo `UnionPresenter` nem garantia alocação global ótima 1-para-1 entre colunas do mesmo arquivo.

## Decisão
1. **Substituir a lista *hard-coded* por um contrato extensível `ColumnAligner(Protocol)`** e pela implementação padrão **`HybridSchemaAligner`** em `src/support_utils/unifier/aligner.py`:
   - **Similaridade léxica e de abreviação** (sem dicionário fixo): tokenização com separação de `camelCase`/`snake_case`, detecção de truncamento por prefixo (`"Mat."` → `"Matrícula"`), contração consonantal (`"Dt."` → `"Data"`, `"Qtd"` → `"Quantidade"`), fallback `JaroWinkler` (`>= 0.82`) e guarda contra conflito numérico (`"Nota P1"` × `"Nota P2"`).
   - **Perfil estatístico de conteúdo (`ColumnProfile`)**: classifica até 100 células não vazias por coluna (`email`, `date`, `code_digits`, `numeric`, `person_text`, `short_text`) + comprimento mediano de dígitos e conjunto de valores normalizados.
   - **Veto por incompatibilidade de dados**: quando nome parece similar mas perfis divergem fortemente (ex.: `"Mat."` texto × `"Matrícula"` 9 dígitos), derruba o score para impedir colisão silenciosa.
   - **Promoção por evidência forte de conteúdo**: sobreposição real de valores de alta entropia (ex.: `"RA"` × `"Matrícula"` compartilhando matrículas) ou identidade estrutural única (duas colunas `email`) eleva o score automaticamente.
   - **Alocação global ótima 1-para-1**: Algoritmo Húngaro puro (`hungarian_max_assignment`) maximiza a soma de afinidades garantindo que duas colunas do mesmo arquivo nunca colidam na mesma posição.
2. **Suporte opcional a aliases declarativos externos**: `load_aliases_from_json(path)` permite que equipes declarem equivalências organizacionais opacas em JSON sem modificar o código Python.
3. **Proteção contra arquivos homônimos**: `build_unique_file_labels(paths)` desambigua automaticamente arquivos de pastas distintas que compartilham o mesmo nome (`pasta_a/dados.csv` × `pasta_b/dados.csv`).

## Consequências
- **Positivas:** zero manutenção de listas *hard-coded*, resolução automática de abreviações em qualquer domínio, prevenção de falsos positivos por tipo de dados e extensibilidade OCP/DIP.
- **Negativas:** maior complexidade algorítmica interna em `aligner.py` (mitigada por funções puras pequenas e 95% de cobertura de testes unitários); quando não há amostras de dados (uso somente por cabeçalhos), a camada de perfil permanece neutra e apenas os sinais léxicos/posicionais atuam.
