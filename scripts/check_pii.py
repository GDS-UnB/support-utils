"""Verificador automatico anti-PII para prevencao de vazamentos LGPD no repositorio."""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

PERSONAL_EMAIL_DOMAINS = (
    "gmail.com",
    "outlook.com",
    "hotmail.com",
    "yahoo.com",
    "icloud.com",
    "live.com",
)
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
ELEVEN_DIGITS_RE = re.compile(r"(?<!\d)\d{11}(?!\d)")

TEXT_EXTENSIONS = {
    ".py",
    ".md",
    ".json",
    ".txt",
    ".toml",
    ".yml",
    ".yaml",
    ".properties",
    ".bat",
    ".sh",
    ".csv",
}


def is_valid_cpf(digits: str) -> bool:
    """Valida digitos verificadores de CPF brasileiro (evita bloquear IDs sinteticos)."""
    if len(digits) != 11 or len(set(digits)) == 1:
        return False
    for check_pos in (9, 10):
        total = sum(int(digits[i]) * (check_pos + 1 - i) for i in range(check_pos))
        expected = (total * 10) % 11
        if expected == 10:
            expected = 0
        if expected != int(digits[check_pos]):
            return False
    return True


def tracked_files() -> list[Path]:
    out = subprocess.check_output(["git", "ls-files"], text=True)
    return [Path(line.strip()) for line in out.splitlines() if line.strip()]


def scan_repository() -> int:
    violations: list[str] = []
    for path in tracked_files():
        if path.suffix.lower() not in TEXT_EXTENSIONS or not path.exists():
            continue
        content = path.read_text(encoding="utf-8", errors="ignore")
        for email in sorted(set(EMAIL_RE.findall(content))):
            domain = email.lower().split("@", 1)[1]
            if domain in PERSONAL_EMAIL_DOMAINS:
                violations.append(f"{path}: e-mail pessoal detectado -> {email}")
        for num in sorted(set(ELEVEN_DIGITS_RE.findall(content))):
            if num.startswith("900000000"):
                continue
            if is_valid_cpf(num):
                violations.append(f"{path}: possivel CPF valido detectado -> {num}")

    if violations:
        print("ERRO [anti-PII]: Possiveis dados pessoais encontrados em arquivos versionados:")
        for item in violations:
            print(f"  - {item}")
        print("\nSubstitua por dados 100% sinteticos (ex: '@exemplo.local' e '90000000001').")
        return 1

    print("OK [anti-PII]: Nenhum dado pessoal detectado nos arquivos versionados.")
    return 0


if __name__ == "__main__":
    sys.exit(scan_repository())
