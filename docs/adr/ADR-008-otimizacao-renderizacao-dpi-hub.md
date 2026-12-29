# ADR-008: Otimização de Renderização, DPI Multiplataforma e Lista Nativa no Hub

- **Status:** Aceita
- **Data:** 2026-12-28

## Contexto
Testes manuais no Windows revelaram três gargalos severos no Hub Gráfico (`customtkinter 6.0.0`):
1. **Delay de 2–3 segundos** ao alternar `Aprovar` / `Rejeitar` / `Pendente` em *Aprovar e Gerar Base*, pois `ApprovalView._render_decisions()` destruía e recriava até 120 linhas (~720 widgets `CTk*` / ~1.320 HWNDs GDI), disparando remoções lineares $O(N^2)$ em `ScalingTracker.remove_widget()`.
2. **Saltos, piscada (`-alpha 0.15`) e estado *"Não está respondendo"*** ao redimensionar ou arrastar a janela entre monitores com DPI diferente, agravados por:
   - loop global de DPI a cada `100 ms` no `ScalingTracker`;
   - bug real em `CTk.block_update_dimensions_event()` (atribui `False` em vez de `True`) somado à trava `minsize = maxsize` por `1.000 ms`;
   - instanciação *eager* das 6 views no arranque (todas recebendo recálculos síncronos mesmo ocultas).
3. **Deformação momentânea (*tearing*) em scroll rápido**, limitação inerente ao `Canvas.create_window()` do Tkinter/GDI no Windows quando centenas de HWNDs filhos são deslocados com `yscrollincrement=1` sem compositor GPU.

## Decisão
1. **DPI multiplataforma sem *monkey-patch* frágil (Opção A):**
   - Chamar `ctk.deactivate_automatic_dpi_awareness()` em todos os SOs (elimina o loop de `100 ms`, a piscada `-alpha 0.15` e o bug do `CTk` no Windows; é 100% neutro no Linux e macOS, onde o CustomTkinter já retorna escala `1.0`).
   - Somente no Windows (`sys.platform.startswith("win")`), ativar `SetProcessDpiAwareness(1)` (*System-DPI Aware* via `getattr(ctypes, "windll", None)`), delegando o escalonamento entre monitores à GPU do Windows DWM.
   - Suportar escala manual multiplataforma opcional pela variável de ambiente `SUPPORT_UTILS_SCALE` (`0.7`–`2.0`).
2. **Carregamento *lazy* das abas e chrome fixo fora do scroll:**
   - `SupportHubApp` instancia apenas `HomeView` no arranque; demais views nascem sob demanda na primeira visita.
   - `BaseModuleView` passa a usar 3 faixas fixas (`_header_frame`, `_scroll_body` central rolável e `_footer_frame`), reduzindo os widgets deslocados durante o scroll.
3. **Atualização *in-place* $O(1)$ e widgets nativos leves em listas densas:**
   - `ApprovalView` combina filtros rápidos, busca com *debounce* (`200 ms`), paginação de 25 linhas e linhas nativas `tk.Frame` / `tk.Label` / `tk.Button` (zero `CTkCanvas` por linha). Alterar o status de uma linha atualiza apenas as cores em `_row_refs[real_idx]` (`< 5 ms`).
   - `UnionGridEditorDialog` substitui os `CTkComboBox` das células de arquivos por `ttk.Combobox` nativo, reduzindo drasticamente os HWNDs no scroll horizontal.
   - `HomeView` aplica *debounce* (`100 ms`) no recálculo de `wraplength` durante `<Configure>`.

## Consequências
- **Positivas:** clique em *Aprovar/Rejeitar/Pendente* instantâneo (`< 15 ms`), zero congelamentos ao mover entre monitores ou redimensionar, zero novas dependências, portabilidade limpa para Windows/Linux/macOS e arquitetura MVP preservada.
- **Negativas / Critério futuro:** no Windows, monitores secundários com escala muito diferente da principal podem apresentar leve suavização do DWM; migração para `PySide6` ou `pywebview` só será avaliada caso o Hub passe a exigir grades editáveis gigantes (milhares de células simultâneas) ou dashboards gráficos ricos.
