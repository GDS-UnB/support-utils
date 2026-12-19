"""Assistente interativo genérico com janelas gráficas (com fallback para terminal)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


class InteractiveConfigWizard:
    """Conduz usuários sem familiaridade técnica na seleção das bases de qualquer cenário."""

    @staticmethod
    def run(current_cfg: dict[str, Any], repo_root: Path, save_target: Path) -> dict[str, Any]:
        cfg = json.loads(json.dumps(current_cfg))
        print("\n=== Assistente de Reconciliação Multi-Sinal ===")
        print("Vamos selecionar as planilhas passo a passo.\n")

        use_gui = False
        root = None
        filedialog = None
        try:
            import tkinter as tk
            from tkinter import filedialog as tk_filedialog

            root = tk.Tk()
            root.withdraw()
            root.attributes("-topmost", True)
            filedialog = tk_filedialog
            use_gui = True
        except Exception:
            root = None

        def pick_file(title: str, optional: bool = False) -> str:
            if use_gui and filedialog is not None:
                print(f"-> Selecione na janela: {title}")
                chosen = filedialog.askopenfilename(
                    title=title,
                    initialdir=str(repo_root),
                    filetypes=[("Planilhas CSV ou Excel", "*.csv *.xlsx"), ("Todos os arquivos", "*.*")],
                )
                if chosen:
                    return chosen
                if optional:
                    return ""
            prompt = f"{title}{' (Enter para pular)' if optional else ''}: "
            return input(prompt).strip().strip('"')

        def pick_dir(title: str, default_dir: Path) -> str:
            if use_gui and filedialog is not None:
                print(f"-> Selecione a pasta na janela: {title}")
                chosen = filedialog.askdirectory(title=title, initialdir=str(default_dir))
                if chosen:
                    return chosen
            entered = input(f"{title} [Enter para '{default_dir}']: ").strip().strip('"')
            return entered or str(default_dir)

        cfg["arquivos"]["base_principal"] = pick_file(
            "1/4 - Base Principal (registros que você quer conciliar/corrigir)"
        )
        cfg["arquivos"]["base_candidata"] = pick_file(
            "2/4 - Base Candidata (onde os dados correspondentes serão buscados)"
        )
        cfg["arquivos"]["base_referencia_oficial"] = pick_file(
            "3/4 - Base de Referência Oficial anti-colisão (opcional; pule se a Base Candidata já for a lista oficial)",
            optional=True,
        )
        principal_parent = (
            Path(cfg["arquivos"]["base_principal"]).parent if cfg["arquivos"]["base_principal"] else repo_root
        )
        cfg["arquivos"]["pasta_saida"] = pick_dir(
            "4/4 - Pasta onde salvar o relatório Excel", principal_parent / "reconciliacao_output"
        )

        if root is not None:
            root.destroy()

        filtrar = (
            input(
                "\nDeseja filtrar apenas candidatos ativos com valor/nota > 0 (ex: notas do app)? (S/N) [N]: "
            )
            .strip()
            .lower()
        )
        cfg["opcoes"]["filtrar_candidatos_ativos"] = filtrar == "s"

        salvar = (
            input("Deseja salvar essas escolhas no config_reconciliacao.json? (S/N) [N]: ").strip().lower()
        )
        if salvar == "s":
            with open(save_target, "w", encoding="utf-8") as f:
                json.dump(cfg, f, ensure_ascii=False, indent=2)
            print(f"Configuração salva em: {save_target}")

        return cfg
