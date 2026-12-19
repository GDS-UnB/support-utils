"""Janela grafica de preparacao inicial (.venv + dependencias) usando apenas stdlib tkinter.

Executa antes de qualquer dependencia externa ser instalada. Se o ambiente ja estiver pronto,
retorna 0 imediatamente (<100ms) sem exibir janela.
"""

from __future__ import annotations

import queue
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import ttk

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from support_core.bootstrap import ensure_environment, is_environment_ready  # noqa: E402


def _run_bootstrap_gui(repo_root: Path) -> int:
    result_code = {"code": 1}
    cancel_event = threading.Event()
    events: queue.Queue[tuple[str, object]] = queue.Queue()

    root = tk.Tk()
    root.title("Preparando Central Guardioes da Saude")
    root.geometry("520x300")
    root.resizable(False, False)
    root.configure(bg="#F8FAFC")

    frame = tk.Frame(root, bg="#F8FAFC", padx=28, pady=24)
    frame.pack(fill="both", expand=True)

    title_lbl = tk.Label(
        frame,
        text="Preparando ferramentas...",
        font=("Segoe UI", 14, "bold"),
        fg="#0F172A",
        bg="#F8FAFC",
        anchor="w",
    )
    title_lbl.pack(fill="x")

    desc_lbl = tk.Label(
        frame,
        text="Na primeira execucao (ou apos atualizacoes), baixamos as bibliotecas necessarias automaticamente.",
        font=("Segoe UI", 9),
        fg="#475569",
        bg="#F8FAFC",
        wraplength=460,
        justify="left",
        anchor="w",
    )
    desc_lbl.pack(fill="x", pady=(6, 18))

    status_var = tk.StringVar(value="Verificando ambiente...")
    status_lbl = tk.Label(
        frame,
        textvariable=status_var,
        font=("Segoe UI", 10, "bold"),
        fg="#1F4E78",
        bg="#F8FAFC",
        anchor="w",
    )
    status_lbl.pack(fill="x")

    progress = ttk.Progressbar(frame, mode="determinate", maximum=3, length=460)
    progress.pack(fill="x", pady=(8, 12))

    detail_frame = tk.Frame(frame, bg="#F8FAFC")
    detail_text = tk.Text(detail_frame, height=6, wrap="word", font=("Consolas", 8))
    detail_text.pack(fill="both", expand=True)
    detail_visible = {"shown": False}

    def toggle_details() -> None:
        if detail_visible["shown"]:
            detail_frame.pack_forget()
            detail_btn.configure(text="Ver detalhes tecnicos")
            root.geometry("520x300")
            detail_visible["shown"] = False
        else:
            detail_frame.pack(fill="both", expand=True, pady=(4, 8))
            detail_btn.configure(text="Ocultar detalhes tecnicos")
            root.geometry("520x420")
            detail_visible["shown"] = True

    btn_row = tk.Frame(frame, bg="#F8FAFC")
    btn_row.pack(fill="x", side="bottom")

    detail_btn = tk.Button(btn_row, text="Ver detalhes tecnicos", command=toggle_details, relief="flat")
    detail_btn.pack(side="left")

    action_btn = tk.Button(
        btn_row,
        text="Cancelar",
        command=lambda: cancel_event.set(),
        bg="#E2E8F0",
        fg="#0F172A",
        relief="flat",
        padx=14,
        pady=4,
    )
    action_btn.pack(side="right")

    def worker() -> None:
        try:
            log = ensure_environment(
                repo_root,
                on_progress=lambda step, total, msg: events.put(("progress", (step, total, msg))),
                cancel_event=cancel_event,
            )
            events.put(("done", log))
        except Exception as exc:
            events.put(("error", str(exc)))

    def start_worker() -> None:
        cancel_event.clear()
        progress.configure(value=0)
        status_var.set("Iniciando preparacao...")
        action_btn.configure(text="Cancelar", command=lambda: cancel_event.set())
        threading.Thread(target=worker, daemon=True).start()

    def poll() -> None:
        try:
            while True:
                kind, payload = events.get_nowait()
                if kind == "progress" and isinstance(payload, tuple):
                    step, total, msg = int(payload[0]), int(payload[1]), str(payload[2])
                    progress.configure(maximum=total, value=step)
                    status_var.set(f"Etapa {step}/{total} — {msg}")
                elif kind == "done":
                    result_code["code"] = 0
                    root.destroy()
                    return
                elif kind == "error":
                    status_lbl.configure(fg="#B91C1C")
                    status_var.set("Nao foi possivel concluir a preparacao.")
                    detail_text.delete("1.0", "end")
                    detail_text.insert("1.0", str(payload))
                    if not detail_visible["shown"]:
                        toggle_details()
                    action_btn.configure(text="Tentar novamente", command=start_worker)
        except queue.Empty:
            pass
        root.after(80, poll)

    start_worker()
    root.after(80, poll)
    root.mainloop()
    return result_code["code"]


def main(argv: list[str] | None = None) -> int:
    _ = argv
    if is_environment_ready(_REPO_ROOT):
        return 0
    return _run_bootstrap_gui(_REPO_ROOT)


if __name__ == "__main__":
    sys.exit(main())
