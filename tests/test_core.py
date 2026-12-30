"""Testes unitarios da camada compartilhada support_core."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import openpyxl
import pandas as pd
import pytest

from support_utils.core.bootstrap import (
    HASH_FILENAME,
    compute_requirements_hash,
    ensure_environment,
    ensure_src_pth,
    get_venv_python,
    get_venv_site_packages,
    is_environment_ready,
)
from support_utils.core.config import load_json_config, resolve_path, save_json_config, validate_required_keys
from support_utils.core.io import (
    CsvTabularReader,
    CsvTabularWriter,
    ExcelTabularReader,
    SheetSpec,
    StyledExcelWriter,
    TabularReaderFactory,
    TabularWriterFactory,
)
from support_utils.core.os_utils import configure_logging, open_path_cross_platform
from support_utils.core.text import (
    clean_digits,
    normalize_col_label,
    normalize_name,
    parse_float,
    significant_tokens,
    strip_accents,
    strip_trailing_dot_zero,
)


def test_text_normalizers_and_strip_trailing_dot_zero() -> None:
    assert strip_accents("João Vítor") == "Joao Vitor"
    assert normalize_col_label("  Matrícula_Aluno - UnB ") == "matricula aluno unb"
    assert normalize_name("  Ana Lúcia, da Silva! ") == "ANA LUCIA DA SILVA"
    assert significant_tokens("ANA LUCIA DA SILVA") == ["ANA", "LUCIA", "SILVA"]
    assert strip_trailing_dot_zero("241026048.0") == "241026048"
    assert strip_trailing_dot_zero("v1.2.0") == "v1.2"
    assert strip_trailing_dot_zero(None) == ""
    assert clean_digits("900.000.000-01") == "90000000001"
    assert parse_float("1.234,56") == pytest.approx(1234.56)
    assert parse_float("8,9") == pytest.approx(8.9)
    assert parse_float("") == 0.0


def test_csv_reader_cp1252_semicolon_preserves_leading_zeros(tmp_path: Path) -> None:
    csv_file = tmp_path / "eventos_ptbr.csv"
    content = "MATRÍCULA;NOME;OBS\n000123456;João Café;“ok”\n"
    csv_file.write_bytes(content.encode("cp1252"))

    df = CsvTabularReader().read(csv_file)
    assert list(df.columns) == ["MATRÍCULA", "NOME", "OBS"]
    assert df.iloc[0]["MATRÍCULA"] == "000123456"
    assert df.iloc[0]["NOME"] == "João Café"


def test_excel_reader_supports_sheet_name_and_text_preservation(tmp_path: Path) -> None:
    xlsx = tmp_path / "multi.xlsx"
    wb = openpyxl.Workbook()
    ws1 = wb.active
    assert ws1 is not None
    ws1.title = "Resumo"
    ws1.append(["INFO"])
    ws1.append(["cabecalho"])

    ws2 = wb.create_sheet("Dados")
    ws2.append(["MATRICULA", "NOME"])
    ws2.append(["001234567", "Maria Exemplo"])
    wb.save(xlsx)

    df = ExcelTabularReader().read(xlsx, sheet_name="Dados")
    assert df.iloc[0]["MATRICULA"] == "001234567"
    assert df.iloc[0]["NOME"] == "Maria Exemplo"


def test_reader_and_writer_factories_roundtrip(tmp_path: Path) -> None:
    df = pd.DataFrame([{"MATRICULA": "009998887", "NOME": "Ação Teste", "NotaFinal": 8.9}])
    rf = TabularReaderFactory.create_default()
    wf = TabularWriterFactory.create_default()

    csv_out = wf.write([SheetSpec(title="Dados", df=df)], tmp_path / "saida.csv")
    raw_bytes = csv_out.read_bytes()
    assert raw_bytes.startswith(b"\xef\xbb\xbf")  # UTF-8 BOM para Excel PT-BR

    df_back = rf.read(csv_out)
    assert df_back.iloc[0]["MATRICULA"] == "009998887"
    assert df_back.iloc[0]["NOME"] == "Ação Teste"

    xlsx_out = wf.write(
        [SheetSpec(title="Dados_Extraidos/Teste:1", df=df)],
        tmp_path / "saida.xlsx",
    )
    wb = openpyxl.load_workbook(xlsx_out)
    assert len(wb.sheetnames[0]) <= 31
    assert "/" not in wb.sheetnames[0]
    assert ":" not in wb.sheetnames[0]


def test_styled_excel_writer_permission_error_message(tmp_path: Path) -> None:
    df = pd.DataFrame([{"A": "1"}])
    with patch.object(openpyxl.Workbook, "save", side_effect=PermissionError("locked")):
        with pytest.raises(PermissionError, match="aberto no Excel"):
            StyledExcelWriter().write([SheetSpec(title="Dados", df=df)], tmp_path / "locked.xlsx")


def test_csv_writer_requires_sheet(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="Nenhuma tabela"):
        CsvTabularWriter().write([], tmp_path / "empty.csv")


def test_config_loader_helpers(tmp_path: Path) -> None:
    target_dir = tmp_path / "dados" / "eventos"
    target_dir.mkdir(parents=True)
    resolved = resolve_path("dados/eventos/saida.xlsx", [tmp_path])
    assert resolved == (target_dir / "saida.xlsx").resolve()

    cfg_path = save_json_config({"input_dir": "dados"}, tmp_path / "cfg.json")
    loaded = load_json_config(cfg_path)
    assert loaded == {"input_dir": "dados"}
    validate_required_keys(loaded, ["input_dir"])

    with pytest.raises(ValueError, match="ausentes"):
        validate_required_keys(loaded, ["missing_key"])

    bad_json = tmp_path / "bad.json"
    bad_json.write_text('{"a": 1,}', encoding="utf-8")
    with pytest.raises(ValueError, match="linha"):
        load_json_config(bad_json)


def test_bootstrap_hash_and_ready_check(tmp_path: Path) -> None:
    req = tmp_path / "requirements.txt"
    req.write_text("pandas>=2.2\n", encoding="utf-8")
    assert not is_environment_ready(tmp_path)

    py_dir = tmp_path / ".venv" / "Scripts"
    py_dir.mkdir(parents=True)
    (py_dir / "python.exe").write_text("", encoding="utf-8")
    bin_dir = tmp_path / ".venv" / "bin"
    bin_dir.mkdir(parents=True)
    (bin_dir / "python").write_text("", encoding="utf-8")

    assert not is_environment_ready(tmp_path)

    digest = compute_requirements_hash(req)
    (tmp_path / ".venv" / HASH_FILENAME).write_text(digest, encoding="utf-8")
    assert not is_environment_ready(tmp_path)

    ensure_src_pth(tmp_path)
    assert is_environment_ready(tmp_path)

    req.write_text("pandas>=2.3\n", encoding="utf-8")
    assert not is_environment_ready(tmp_path)


def test_bootstrap_ensure_environment_flows(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import subprocess
    import threading
    import venv

    from support_utils.core import bootstrap

    orig_run_step = bootstrap._run_step
    req = tmp_path / "requirements.txt"
    req.write_text("pandas>=2.2\n", encoding="utf-8")
    py_exe = get_venv_python(tmp_path)
    assert ".venv" in str(py_exe)
    assert "site-packages" in str(get_venv_site_packages(tmp_path))

    # Create fake EnvBuilder
    def _fake_create(self: venv.EnvBuilder, env_dir: str) -> None:
        target = Path(env_dir) / ("Scripts" if bootstrap.sys.platform.startswith("win") else "bin")
        target.mkdir(parents=True, exist_ok=True)
        (target / ("python.exe" if bootstrap.sys.platform.startswith("win") else "python")).write_text("")

    monkeypatch.setattr(venv.EnvBuilder, "create", _fake_create)
    progress_calls: list[tuple[int, int, str]] = []
    monkeypatch.setattr(bootstrap, "_run_step", lambda *a, **kw: (0, "ok\n"))
    log = ensure_environment(tmp_path, on_progress=lambda s, t, m: progress_calls.append((s, t, m)))
    assert "Ambiente virtual criado" in log
    assert len(progress_calls) == 3
    assert is_environment_ready(tmp_path)

    # Cancel event
    ev = threading.Event()
    ev.set()
    with pytest.raises(RuntimeError, match="cancelada"):
        ensure_environment(tmp_path, cancel_event=ev)

    # pip failure
    monkeypatch.setattr(bootstrap, "_run_step", lambda *a, **kw: (1, "err"))
    with pytest.raises(RuntimeError, match="Nao foi possivel instalar"):
        ensure_environment(tmp_path)

    # Real _run_step smoke
    code, out = orig_run_step([bootstrap.sys.executable, "-c", "print('hello')"], tmp_path, cancel_event=None)
    assert code == 0
    assert "hello" in out
    assert compute_requirements_hash(tmp_path / "missing.txt") == ""

    # stdout=None edge case
    class _FakeProc:
        stdout = None

        def wait(self) -> int:
            return 0

    monkeypatch.setattr(subprocess, "Popen", lambda *a, **kw: _FakeProc())
    assert orig_run_step(["noop"], tmp_path) == (0, "")


def test_os_utils_logging_and_open_cross_platform(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import os
    import subprocess

    from support_utils.core import os_utils

    configure_logging(verbose=True)
    configure_logging(verbose=False)
    assert open_path_cross_platform(tmp_path / "nope.xlsx") is False

    f = tmp_path / "ok.txt"
    f.write_text("ok", encoding="utf-8")

    monkeypatch.setattr(os_utils.sys, "platform", "darwin")
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **kw: None)
    assert open_path_cross_platform(f) is True

    monkeypatch.setattr(os_utils.sys, "platform", "linux")
    assert open_path_cross_platform(f) is True

    monkeypatch.setattr(os_utils.sys, "platform", "win32")
    monkeypatch.setattr(os, "startfile", lambda p: None, raising=False)
    assert open_path_cross_platform(f) is True

    def _boom(_p: str) -> None:
        raise OSError("denied")

    monkeypatch.setattr(os, "startfile", _boom, raising=False)
    assert open_path_cross_platform(f) is False


def test_get_app_root_dev_and_frozen_modes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from support_utils.core import os_utils
    from support_utils.core.os_utils import get_app_root

    # Dev mode
    dev_root = get_app_root()
    assert (dev_root / "configs").is_dir()

    # Frozen mode with configs inside _MEIPASS
    meipass_dir = tmp_path / "meipass"
    (meipass_dir / "configs").mkdir(parents=True)
    exe_dir = tmp_path / "app"
    exe_dir.mkdir()
    fake_exe = exe_dir / "CentralSuporteGDS.exe"
    fake_exe.write_bytes(b"")

    monkeypatch.setattr(os_utils.sys, "frozen", True, raising=False)
    monkeypatch.setattr(os_utils.sys, "_MEIPASS", str(meipass_dir), raising=False)
    monkeypatch.setattr(os_utils.sys, "executable", str(fake_exe))
    assert get_app_root() == meipass_dir

    # Frozen mode fallback when configs sits beside executable
    empty_meipass = tmp_path / "empty_mei"
    empty_meipass.mkdir()
    (exe_dir / "configs").mkdir()
    monkeypatch.setattr(os_utils.sys, "_MEIPASS", str(empty_meipass), raising=False)
    assert get_app_root() == exe_dir

    # Frozen mode fallback to _MEIPASS when neither has configs
    (exe_dir / "configs").rmdir()
    assert get_app_root() == empty_meipass

    # Frozen mode without _MEIPASS
    monkeypatch.delattr(os_utils.sys, "_MEIPASS", raising=False)
    assert get_app_root() == exe_dir
