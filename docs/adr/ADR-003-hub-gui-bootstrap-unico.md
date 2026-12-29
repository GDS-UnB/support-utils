# ADR-003: Hub Grafico Unificado em MVP + Executavel Unico com Auto-Bootstrap

- **Status:** Aceita
- **Data:** 2026-12-19

## Contexto
A maior parte da equipe de suporte nao possui familiaridade com terminal, ambientes virtuais Python, JSON ou Regex.

## Decisao
1. Substituir menus CLI por um **Hub Grafico Unificado (`support_hub/`, atual `src/support_utils/hub/` conforme [ADR-005](ADR-005-layout-src-pacote-unico.md))** baseado em `customtkinter`, estruturado em **MVP** (Presenters 100% testaveis sem display) e seguindo as **10 Heuristicas de Nielsen**.
2. Consolidar instalacao e execucao em um **unico executavel** (`executar_suporte.bat` / `.sh`), usando `support_hub/bootstrap_splash.py` (atual `src/support_utils/hub/bootstrap_splash.py`, 100% `tkinter` stdlib) para criar `.venv` e baixar dependencias automaticamente quando necessario.

## Consequencias
- **Positivas:** onboarding em 1 duplo clique, zero janela de console no Windows (`pythonw.exe`), erros legiveis (`ErrorCard`) e testes rapidos dos Presenters no CI headless.
- **Negativas:** em distribuicoes Linux minimas, o usuario precisa do pacote de sistema `python3-tk`.

> **Nota histórica:** os caminhos originais foram unificados sob `src/support_utils/hub/` conforme a [ADR-005](ADR-005-layout-src-pacote-unico.md). A execução assíncrona sem travamentos e o cancelamento imediato de tarefas CPU-bound foram evoluídos conforme a [ADR-006](ADR-006-isolamento-processos-fila-hub.md). Na grade posicional do UNION, os antigos botões `↑`/`↓` foram substituídos por manipulação direta (`⋮⋮` *Drag-and-Drop* + `ComboBox` numérico editável em `Ordem`), botão `✕` fixo à direita em qualquer resolução e histórico **Desfazer** (Nielsen #3, #5 e #8). As otimizações de DPI multiplataforma, *lazy tabs*, chrome fixo e lista nativa *in-place* $O(1)$ estão registradas na [ADR-008](ADR-008-otimizacao-renderizacao-dpi-hub.md).
