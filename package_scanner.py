#!/usr/bin/env python3
"""Empacota o scanner em um ZIP simples para copiar para um computador Windows."""

from __future__ import annotations

from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

PACKAGE_NAME = "cq_document_scanner_windows.zip"
FILES = [
    "README.md",
    "run_scanner_windows.bat",
    "collect_inventory_powershell.ps1",
    "requirements.txt",
    "requirements-ocr.txt",
    "cq_document_scanner/__init__.py",
    "cq_document_scanner/scanner.py",
]


def main() -> int:
    root = Path(__file__).resolve().parent
    output = root / PACKAGE_NAME
    if output.exists():
        output.unlink()

    with ZipFile(output, "w", compression=ZIP_DEFLATED) as archive:
        for relative_name in FILES:
            path = root / relative_name
            if not path.exists():
                raise FileNotFoundError(f"Arquivo obrigatório não encontrado: {relative_name}")
            archive.write(path, arcname=f"cq_document_scanner_windows/{relative_name}")

    print(f"Pacote gerado: {output}")
    print("Copie esse ZIP para o Windows, extraia em uma pasta local e rode run_scanner_windows.bat.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
