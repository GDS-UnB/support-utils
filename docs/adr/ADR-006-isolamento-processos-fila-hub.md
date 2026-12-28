# ADR-006: Isolamento de Tarefas Pesadas em Processo Filho e Fila Segura no Hub

- **Status:** Aceita
- **Data:** 2026-12-28

## Contexto
Durante testes manuais do Hub Gráfico no Windows, observou-se que:
1. Clicar em **"Converter agora"** no módulo *PDF para Planilha* congelava a interface inteira (*"Não está respondendo"*) até o término da operação, inviabilizando o acompanhamento pela barra de progresso e pelos detalhes do andamento (com reflexo mais leve em *Cruzar e Corrigir*).
2. As views (`PdfView`, `ReconcileView` e `UnionView`) chamavam `self.after(0, ...)` diretamente a partir de *worker threads*, violando o modelo de thread única do Tcl/Tk no Windows.
3. O `pdfplumber`/`pdfminer.six` é Python puro intensivo em CPU; mesmo em `threading.Thread`, retém o GIL por segundos seguidos por página, impedindo a thread principal da GUI de redesenhar a tela.

## Decisão
1. **Isolar tarefas pesadas de CPU/GIL em processo filho (`multiprocessing` com contexto `spawn`)**:
   - Criar `src/support_utils/hub/presenters/workers.py` com funções de nível de módulo pickláveis e sem imports de GUI (`run_pdf_conversion_worker`, `run_reconcile_worker`).
   - Reconciliação devolve apenas `(result.stats, saved_path)` via IPC, evitando serializar DataFrames grandes.
   - Chamar `multiprocessing.freeze_support()` em `hub/app.py` e `cli.py`.
2. **Comunicação via fila segura (`TaskEvent` em `mp.Queue` / `queue.Queue`) drenada via *polling* sob demanda (`after(50, poll)`) na thread principal**:
   - Centralizar o ciclo em `TaskRunner` (`presenters/base.py`) e `BaseModuleView.run_background_task` (`views/base_view.py`).
   - Aplicar *coalescing* de eventos de progresso no mesmo ciclo de 50 ms (anexando todas as mensagens no log e repintando a barra apenas uma vez).
   - O timer só existe enquanto há tarefa em execução (0% CPU quando ocioso).
3. **Por que *polling* sob demanda e não interrupção/*push* no Tkinter/Windows?**
   - **Sinais POSIX (`signal`)**: indisponíveis de forma genérica no Windows e inseguros para interromper o loop Win32/Tcl.
   - **`tk.createfilehandler`**: suportado apenas em sistemas Unix/Linux; indisponível no Tkinter/Windows.
   - **`event_generate` / `after` cross-thread**: exigem o *lock* interno do interpretador Tcl e provocam *deadlocks* / `TclError` com diálogos nativos abertos ou ao fechar abas.
   - **Fila nativa Win32 (`PostMessageW`)**: exigiria reescrever o Hub sobre Qt/PySide6 (~120 MB adicionais).
4. **Progresso visual contínuo e cancelamento imediato**:
   - `ProgressPanel` inicia em modo `indeterminate` animado e muda automaticamente para `determinate` com percentual (`0%..100%`) ao receber o primeiro passo positivo; limpa o log da execução anterior.
   - Cancelar uma tarefa em processo filho aciona `terminate()` + `join(timeout=1.0)`, encerrando imediatamente mesmo no meio de uma página pesada.

## Consequências
- **Positivas:** janela nunca trava (*"Não está respondendo"*), progresso real em tempo real (incluindo leitura, páginas sem tabela e salvamento), cancelamento instantâneo e zero chamadas Tcl fora da thread principal.
- **Negativas:** pequeno overhead inicial (~0,3–0,8 s) no Windows ao criar processo filho via `spawn`; funções worker devem permanecer pickláveis e desacopladas da camada visual.
