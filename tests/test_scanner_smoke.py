from __future__ import annotations

import csv
import tempfile
import unittest
from pathlib import Path

from cq_document_scanner.scanner import ScanConfig, run_scan


class ScannerSmokeTest(unittest.TestCase):
    def test_text_document_generates_expected_outputs_and_fields(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "docs"
            output = Path(tmp) / "out"
            root.mkdir()
            sample = root / "CQ-HPLC-001_CertificadoCalibracao_2025-01-10.txt"
            sample.write_text(
                "\n".join(
                    [
                        "Certificado de calibração RBC Inmetro",
                        "Equipamento: HPLC",
                        "Código: CQ-HPLC-001",
                        "Nº de série: ABC12345",
                        "Modelo: 1260 Infinity",
                        "Fabricante: Agilent",
                        "Data da calibração: 10/01/2025",
                        "Validade: 10/01/2026",
                        "Resultado: Aprovado conforme",
                    ]
                ),
                encoding="utf-8",
            )

            records = run_scan(ScanConfig(root=root, output_dir=output))

            self.assertEqual(len(records), 1)
            self.assertTrue((output / "01_inventario_arquivos.csv").exists())
            self.assertTrue((output / "04_pendencias.csv").exists())
            self.assertTrue((output / "07_resumo_gerencial.html").exists())

            with (output / "01_inventario_arquivos.csv").open(encoding="utf-8-sig") as stream:
                row = next(csv.DictReader(stream, delimiter=";"))

            self.assertEqual(row["document_type"], "certificado_calibracao")
            self.assertEqual(row["equipment_codes"], "CQ-HPLC-001")
            self.assertEqual(row["serial_numbers"], "ABC12345")
            self.assertEqual(row["suppliers_manufacturers"], "agilent")
            self.assertEqual(row["interpreted_latest_expiry"], "2026-01-10")


if __name__ == "__main__":
    unittest.main()
