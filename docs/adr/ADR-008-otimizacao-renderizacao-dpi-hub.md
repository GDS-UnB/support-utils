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
1. **Per-Monitor DPI v2 com *debounce* pós-arraste (sem *monkey-patch* frágil):**
   - Chamar `ctk.deactivate_automatic_dpi_awareness()` em todos os SOs (elimina o loop de `100 ms`, a piscada `-alpha 0.15` e o bug de `CTk.block_update_dimensions_event()` no Windows; é 100% neutro no Linux e macOS, onde o CustomTkinter já retorna escala `1.0`).
   - Somente no Windows (`sys.platform.startswith("win")`), ativar `SetProcessDpiAwarenessContext(PER_MONITOR_AWARE_V2 = -4)` (com fallback para `SetProcessDpiAwareness(2)` e `SetProcessDpiAwareness(1)` via `getattr(ctypes, "windll", None)`), garantindo nitidez nativa tanto em monitores `125%` quanto `100%` (sem reamostragem bilinear do DWM).
   - No arranque (`src/support_utils/hub/dpi.py`), inicializar a escala diretamente a partir de `GetDpiForSystem() / 96.0` antes da criação dos widgets (custo zero de redesenho).
   - Ao mover a janela entre monitores, escutar `<Configure>` com *debounce* de `350 ms`: só após soltar a janela, se o DPI mudou (`GetDpiForWindow`), aplicar passe único no chrome + aba visível (`apply_selective_ctk_scaling`), marcando abas ocultas para reescala sob demanda quando forem abertas.
   - Sobrescrever `SupportHubApp._set_scaling` para corrigir `_block_update_dimensions_event = True`, remover a trava `minsize = maxsize` de `1.000 ms`, preservar janelas maximizadas (`zoomed`) e limitar a área restaurada à área útil do monitor (`GetMonitorInfoW`).
2. **Tipografia em pixels reais + `NativeFontRegistry` + Zoom na barra de status:**
   - Ajustar `FONTS` em `theme.py` para pixels reais equivalentes em `1.0×` (`body = 13`, `small = 12`, `subtitle = 14`, `section = 16`, `title = 24`), já que o CustomTkinter converte tuplas em tamanho negativo (px) e não em pontos (`pt`).
   - Centralizar `tkfont.Font` e estilos `ttk.Style` (`Support.Treeview`, `Support.TCombobox`, tooltips e linhas nativas da aprovação) no `NativeFontRegistry`, atualizando todos os widgets nativos em $O(1)$ quando a escala muda.
   - Oferecer seletor discreto de **Zoom (`90%`, `100%`, `110%`, `125%`)** na barra de status, inicializado por `SUPPORT_UTILS_SCALE` quando definida.
3. **Carregamento *lazy* das abas e chrome fixo fora do scroll:**
   - `SupportHubApp` instancia apenas `HomeView` no arranque; demais views nascem sob demanda na primeira visita.
   - `BaseModuleView` passa a usar 3 faixas fixas (`_header_frame`, `_scroll_body` central rolável e `_footer_frame`), reduzindo os widgets deslocados durante o scroll.
4. **Atualização *in-place* $O(1)$ e widgets nativos leves em listas densas:**
   - `ApprovalView` combina filtros rápidos, busca com *debounce* (`200 ms`), paginação de 25 linhas e linhas nativas `tk.Frame` / `tk.Label` / `tk.Button` (zero `CTkCanvas` por linha). Alterar o status de uma linha atualiza apenas as cores em `_row_refs[real_idx]` (`< 5 ms`).
   - `UnionGridEditorDialog` substitui os `CTkComboBox` das células de arquivos por `ttk.Combobox` nativo e escala as larguras dos painéis fixos proporcionalmente.
   - `HomeView` aplica *debounce* (`100 ms`) no recálculo de `wraplength` durante `<Configure>`.

## Consequências
- **Positivas:** texto nítido e legível em todos os monitores (ex.: `1920×1080` a `125%` e `1360×768` a `100%`) sem embaçamento do DWM, clique em *Aprovar/Rejeitar/Pendente* instantâneo (`< 15 ms`), zero congelamentos ao mover entre monitores ou redimensionar, ajuste de zoom em 1 clique no próprio Hub, zero novas dependências, portabilidade limpa para Windows/Linux/macOS e arquitetura MVP preservada.
- **Negativas / Critério futuro:** em monitores com DPI diferente, ocorre um único ajuste suave ~`350 ms` após soltar a janela no novo monitor (apenas na aba ativa); migração para `PySide6` ou `pywebview` só será avaliada caso o Hub passe a exigir grades editáveis gigantes (milhares de células simultâneas) ou dashboards gráficos ricos.
