#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Diagnóstico documental para gerenciamento de equipamentos do CQ.

A ferramenta varre uma pasta, extrai metadados/texto de documentos, classifica
arquivos por tipo documental, tenta relacioná-los a equipamentos e gera saídas
CSV/JSON/HTML orientadas a inventário, duplicidades, vencimentos e pendências.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import os
import re
import sys
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field, fields
from datetime import date, datetime
from pathlib import Path
from typing import Iterable

SUPPORTED_TEXT_EXTENSIONS = {".csv", ".log", ".md", ".txt"}
SUPPORTED_DOCUMENT_EXTENSIONS = {".docx", ".pdf", ".xlsx"} | SUPPORTED_TEXT_EXTENSIONS
IMAGE_EXTENSIONS = {".bmp", ".jpeg", ".jpg", ".png", ".tif", ".tiff"}
DEFAULT_SUPPORTED_EXTENSIONS = SUPPORTED_DOCUMENT_EXTENSIONS | IMAGE_EXTENSIONS

DOCUMENT_KEYWORDS = {
    "certificado_calibracao": {
        "certificado de calibração": 20,
        "certificado de calibracao": 20,
        "calibração": 8,
        "calibracao": 8,
        "rbc": 12,
        "inmetro": 12,
        "incerteza de medição": 10,
        "incerteza de medicao": 10,
        "padrão rastreável": 8,
        "padrao rastreavel": 8,
    },
    "manutencao": {
        "manutenção preventiva": 18,
        "manutencao preventiva": 18,
        "manutenção corretiva": 18,
        "manutencao corretiva": 18,
        "ordem de serviço": 12,
        "ordem de servico": 12,
        "relatório técnico": 8,
        "relatorio tecnico": 8,
        "assistência técnica": 7,
        "assistencia tecnica": 7,
    },
    "qualificacao": {
        "qualificação de instalação": 18,
        "qualificacao de instalacao": 18,
        "qualificação de operação": 18,
        "qualificacao de operacao": 18,
        "qualificação de desempenho": 18,
        "qualificacao de desempenho": 18,
        "requalificação": 14,
        "requalificacao": 14,
        "qi": 4,
        "qo": 4,
        "qp": 4,
        "qd": 4,
        "protocolo de qualificação": 10,
        "protocolo de qualificacao": 10,
    },
    "pop_procedimento": {
        "procedimento operacional padrão": 18,
        "procedimento operacional padrao": 18,
        "instrução de uso": 12,
        "instrucao de uso": 12,
        "pop": 10,
        "procedimento": 6,
        "manual": 5,
        "revisão": 4,
        "revisao": 4,
    },
    "verificacao": {
        "verificação intermediária": 18,
        "verificacao intermediaria": 18,
        "verificação diária": 14,
        "verificacao diaria": 14,
        "checagem": 8,
        "teste diário": 8,
        "teste diario": 8,
        "controle diário": 8,
        "controle diario": 8,
    },
    "contrato_cotacao": {
        "contrato": 10,
        "cotação": 10,
        "cotacao": 10,
        "proposta": 8,
        "orçamento": 8,
        "orcamento": 8,
        "pedido de compra": 8,
    },
    "relatorio_laudo": {
        "relatório": 7,
        "relatorio": 7,
        "laudo": 9,
        "parecer": 7,
    },
}

EQUIPMENT_TERMS = [
    "hplc",
    "uplc",
    "gc",
    "cromatógrafo",
    "cromatografo",
    "balança",
    "balanca",
    "phmetro",
    "pHmetro",
    "dissolutor",
    "espectrofotômetro",
    "espectrofotometro",
    "karl fischer",
    "estufa",
    "incubadora",
    "centrífuga",
    "centrifuga",
    "banho maria",
    "ultrassom",
    "pipeta",
    "freezer",
    "refrigerador",
    "capela",
    "toc",
]

SUPPLIERS_AND_MANUFACTURERS = [
    "agilent",
    "waters",
    "shimadzu",
    "thermo",
    "mettler",
    "toledo",
    "merck",
    "sartorius",
    "metrohm",
    "perkinelmer",
    "analytik jena",
    "buchi",
    "büchi",
    "erweka",
    "distek",
    "varian",
    "tecan",
    "eppendorf",
    "gilson",
    "hamilton",
    "tecnal",
    "nova ética",
    "nova etica",
]

DATE_PATTERNS = [
    re.compile(r"\b\d{2}[/-]\d{2}[/-]\d{2,4}\b"),
    re.compile(r"\b\d{4}[/-]\d{2}[/-]\d{2}\b"),
]
EQUIPMENT_CODE_RE = re.compile(
    r"\b(CQ[-_\s]?[A-Z]{2,12}[-_\s]?\d{1,6}|EQ[-_\s]?\d{1,6}|EQUIP[-_\s]?\d{1,6}|[A-Z]{2,10}[-_]\d{2,6})\b",
    re.IGNORECASE,
)
SERIAL_RE = re.compile(
    r"\b(n[ºo°]?\s*(?:de\s*)?s[ée]rie|s[ée]rie|serial|serial number)[:\s-]*([A-Z0-9][A-Z0-9\-./]{2,})\b",
    re.IGNORECASE,
)
MODEL_RE = re.compile(r"\b(modelo|model)[:\s-]*([A-Z0-9][A-Z0-9\-./\s]{1,40})", re.IGNORECASE)
REVISION_RE = re.compile(r"\b(?:rev(?:is[aã]o)?|vers[aã]o)[:\s-]*([A-Z0-9.\-]{1,10})\b", re.IGNORECASE)
DOC_NUMBER_RE = re.compile(r"\b(?:documento|doc|pop|certificado|relat[óo]rio|laudo)[:\s-]*([A-Z]{0,8}[-_/]?[0-9]{2,8}(?:[-_/][A-Z0-9]{1,8})?)\b", re.IGNORECASE)
APPROVED_RE = re.compile(r"\b(aprovado|conforme|satisfat[óo]rio|aceito)\b", re.IGNORECASE)
FAILED_RE = re.compile(r"\b(reprovado|n[aã]o conforme|insatisfat[óo]rio|rejeitado|fora de especifica[cç][aã]o)\b", re.IGNORECASE)
EXPIRY_CONTEXT_RE = re.compile(
    r"(?:validade|vencimento|pr[óo]xima calibra[cç][aã]o|pr[óo]xima manuten[cç][aã]o|pr[óo]xima verifica[cç][aã]o|pr[óo]xima requalifica[cç][aã]o)[:\s\w,.-]{0,50}(\d{2}[/-]\d{2}[/-]\d{2,4}|\d{4}[/-]\d{2}[/-]\d{2})",
    re.IGNORECASE,
)
EXECUTION_CONTEXT_RE = re.compile(
    r"(?:data da calibra[cç][aã]o|data de calibra[cç][aã]o|executad[ao] em|realizad[ao] em|data da manuten[cç][aã]o|data de emiss[aã]o)[:\s\w,.-]{0,50}(\d{2}[/-]\d{2}[/-]\d{2,4}|\d{4}[/-]\d{2}[/-]\d{2})",
    re.IGNORECASE,
)


@dataclass
class ScanConfig:
    root: Path
    output_dir: Path
    include_all: bool = False
    enable_ocr: bool = False
    max_pdf_pages: int = 10
    max_xlsx_rows: int = 80
    snippet_chars: int = 1200


@dataclass
class DocumentRecord:
    path: str
    relative_path: str
    folder: str
    file_name: str
    extension: str
    size_kb: float
    modified_at: str
    sha256: str
    text_extracted: bool
    extraction_status: str
    document_type: str
    classification_confidence: float
    classification_reasons: list[str] = field(default_factory=list)
    equipment_codes: list[str] = field(default_factory=list)
    equipment_terms: list[str] = field(default_factory=list)
    serial_numbers: list[str] = field(default_factory=list)
    models: list[str] = field(default_factory=list)
    suppliers_manufacturers: list[str] = field(default_factory=list)
    document_numbers: list[str] = field(default_factory=list)
    revisions: list[str] = field(default_factory=list)
    dates_found: list[str] = field(default_factory=list)
    execution_dates: list[str] = field(default_factory=list)
    expiry_dates: list[str] = field(default_factory=list)
    interpreted_latest_expiry: str = ""
    result_status: str = "nao_identificado"
    duplicate_group: str = ""
    possible_obsolete: bool = False
    snippet: str = ""


@dataclass
class IssueRecord:
    equipment: str
    file_name: str
    issue: str
    risk: str
    suggested_action: str
    source_path: str


def normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").replace("\x00", " ")).strip()


def lower_blob(file_name: str, text: str) -> str:
    return normalize_text(f"{file_name} {text}").lower()


def parse_date(value: str) -> date | None:
    value = value.strip().replace("/", "-")
    formats = ["%d-%m-%Y", "%d-%m-%y", "%Y-%m-%d"]
    for fmt in formats:
        try:
            parsed = datetime.strptime(value, fmt).date()
            if parsed.year < 1950:
                parsed = parsed.replace(year=parsed.year + 100)
            return parsed
        except ValueError:
            continue
    return None


def unique_sorted(values: Iterable[str]) -> list[str]:
    return sorted({normalize_text(v) for v in values if normalize_text(v)})


def file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def extract_text_from_pdf(path: Path, max_pages: int) -> tuple[str, str]:
    try:
        from pypdf import PdfReader
    except ImportError:
        return "", "dependencia_ausente:pypdf"

    try:
        reader = PdfReader(str(path))
        parts = [(page.extract_text() or "") for page in reader.pages[:max_pages]]
        text = normalize_text(" ".join(parts))
        return text, "ok" if text else "sem_texto_extraivel"
    except Exception as exc:  # pragma: no cover - dependent on external file details
        return "", f"erro_pdf:{exc}"


def extract_text_from_docx(path: Path) -> tuple[str, str]:
    try:
        import docx
    except ImportError:
        return "", "dependencia_ausente:python-docx"

    try:
        document = docx.Document(str(path))
        text = normalize_text(" ".join(paragraph.text for paragraph in document.paragraphs))
        return text, "ok" if text else "docx_sem_texto"
    except Exception as exc:  # pragma: no cover
        return "", f"erro_docx:{exc}"


def extract_text_from_xlsx(path: Path, max_rows: int) -> tuple[str, str]:
    try:
        import openpyxl
    except ImportError:
        return "", "dependencia_ausente:openpyxl"

    parts: list[str] = []
    try:
        workbook = openpyxl.load_workbook(str(path), read_only=True, data_only=True)
        for worksheet in workbook.worksheets[:5]:
            parts.append(f"Aba: {worksheet.title}")
            for index, row in enumerate(worksheet.iter_rows(values_only=True), start=1):
                values = [str(value) for value in row if value is not None]
                if values:
                    parts.append(" | ".join(values))
                if index >= max_rows:
                    break
        workbook.close()
        text = normalize_text(" ".join(parts))
        return text, "ok" if text else "xlsx_sem_texto"
    except Exception as exc:  # pragma: no cover
        return "", f"erro_xlsx:{exc}"


def extract_text_file(path: Path) -> tuple[str, str]:
    for encoding in ["utf-8", "latin-1", "cp1252"]:
        try:
            with path.open("r", encoding=encoding, errors="ignore") as stream:
                return normalize_text(stream.read(100_000)), "ok"
        except Exception:
            continue
    return "", "erro_texto"


def extract_text_with_ocr(path: Path, config: ScanConfig, current_text: str) -> tuple[str, str]:
    if current_text or not config.enable_ocr:
        return current_text, ""

    try:
        import pytesseract
        from PIL import Image
    except ImportError:
        return "", "ocr_dependencia_ausente:pytesseract/Pillow"

    if path.suffix.lower() not in IMAGE_EXTENSIONS:
        return "", "ocr_nao_aplicado_para_extensao"

    try:
        text = normalize_text(pytesseract.image_to_string(Image.open(path), lang="por+eng"))
        return text, "ocr_ok" if text else "ocr_sem_texto"
    except Exception as exc:  # pragma: no cover
        return "", f"ocr_erro:{exc}"


def extract_text(path: Path, config: ScanConfig) -> tuple[str, str]:
    extension = path.suffix.lower()
    if extension == ".pdf":
        text, status = extract_text_from_pdf(path, config.max_pdf_pages)
        if not text and config.enable_ocr:
            ocr_text, ocr_status = extract_text_with_ocr(path, config, text)
            return ocr_text, f"{status};{ocr_status}"
        return text, status
    if extension == ".docx":
        return extract_text_from_docx(path)
    if extension == ".xlsx":
        return extract_text_from_xlsx(path, config.max_xlsx_rows)
    if extension in SUPPORTED_TEXT_EXTENSIONS:
        return extract_text_file(path)
    if extension in IMAGE_EXTENSIONS:
        return extract_text_with_ocr(path, config, "")
    return "", "extensao_nao_suportada"


def classify_document(file_name: str, text: str) -> tuple[str, float, list[str]]:
    blob = lower_blob(file_name, text)
    scores: dict[str, int] = {}
    reasons_by_type: dict[str, list[str]] = {}

    for doc_type, weighted_keywords in DOCUMENT_KEYWORDS.items():
        reasons = []
        score = 0
        for keyword, weight in weighted_keywords.items():
            if keyword.lower() in blob:
                score += weight
                reasons.append(keyword)
        scores[doc_type] = score
        reasons_by_type[doc_type] = reasons

    best_type, best_score = max(scores.items(), key=lambda item: item[1])
    if best_score <= 0:
        return "nao_classificado", 0.0, []

    confidence = min(round((best_score / 45) * 100, 1), 100.0)
    return best_type, confidence, reasons_by_type[best_type]


def find_dates(file_name: str, text: str) -> list[str]:
    blob = f"{file_name} {text}"
    found: list[str] = []
    for pattern in DATE_PATTERNS:
        found.extend(pattern.findall(blob))
    return unique_sorted(found)


def latest_interpreted_date(values: Iterable[str]) -> str:
    parsed = [parse_date(value) for value in values]
    parsed = [value for value in parsed if value]
    return max(parsed).isoformat() if parsed else ""


def detect_result_status(text: str) -> str:
    failed = FAILED_RE.search(text or "")
    approved = APPROVED_RE.search(text or "")
    if failed:
        return "potencialmente_reprovado_ou_nao_conforme"
    if approved:
        return "potencialmente_aprovado_ou_conforme"
    return "nao_identificado"


def analyze_file(path: Path, config: ScanConfig) -> DocumentRecord:
    stat = path.stat()
    text, extraction_status = extract_text(path, config)
    doc_type, confidence, reasons = classify_document(path.name, text)
    blob = f"{path.name} {text}"
    dates = find_dates(path.name, text)
    expiry_dates = unique_sorted(EXPIRY_CONTEXT_RE.findall(blob))
    execution_dates = unique_sorted(EXECUTION_CONTEXT_RE.findall(blob))
    equipment_codes = [code.upper().replace("_", "-").replace(" ", "-") for code in EQUIPMENT_CODE_RE.findall(blob)]

    return DocumentRecord(
        path=str(path),
        relative_path=str(path.relative_to(config.root)),
        folder=str(path.parent.relative_to(config.root)) if path.parent != config.root else ".",
        file_name=path.name,
        extension=path.suffix.lower() or "sem_extensao",
        size_kb=round(stat.st_size / 1024, 2),
        modified_at=datetime.fromtimestamp(stat.st_mtime).isoformat(timespec="seconds"),
        sha256=file_hash(path),
        text_extracted=bool(text),
        extraction_status=extraction_status,
        document_type=doc_type,
        classification_confidence=confidence,
        classification_reasons=reasons,
        equipment_codes=unique_sorted(equipment_codes),
        equipment_terms=unique_sorted(term for term in EQUIPMENT_TERMS if term.lower() in lower_blob(path.name, text)),
        serial_numbers=unique_sorted(match[1] for match in SERIAL_RE.findall(blob)),
        models=unique_sorted(match[1].strip(" .;,") for match in MODEL_RE.findall(blob)),
        suppliers_manufacturers=unique_sorted(term for term in SUPPLIERS_AND_MANUFACTURERS if term.lower() in lower_blob(path.name, text)),
        document_numbers=unique_sorted(DOC_NUMBER_RE.findall(blob)),
        revisions=unique_sorted(REVISION_RE.findall(blob)),
        dates_found=dates,
        execution_dates=execution_dates,
        expiry_dates=expiry_dates,
        interpreted_latest_expiry=latest_interpreted_date(expiry_dates),
        result_status=detect_result_status(text),
        possible_obsolete=any(token in lower_blob(path.name, text) for token in ["obsoleto", "substituído", "substituido", "cancelado"]),
        snippet=normalize_text(text)[: config.snippet_chars],
    )


def iter_files(root: Path, include_all: bool) -> list[Path]:
    files = []
    for current_root, _, names in os.walk(root):
        for name in names:
            path = Path(current_root) / name
            if name.startswith("~$"):
                continue
            if include_all or path.suffix.lower() in DEFAULT_SUPPORTED_EXTENSIONS:
                files.append(path)
    return sorted(files)


def assign_duplicate_groups(records: list[DocumentRecord]) -> None:
    hashes = defaultdict(list)
    for record in records:
        hashes[record.sha256].append(record)
    group_number = 1
    for group in hashes.values():
        if len(group) > 1:
            group_id = f"duplicado_exato_{group_number:03d}"
            for record in group:
                record.duplicate_group = group_id
            group_number += 1


def equipment_key(record: DocumentRecord) -> str:
    if record.equipment_codes:
        return record.equipment_codes[0]
    if record.serial_numbers:
        return f"SERIE:{record.serial_numbers[0]}"
    if record.equipment_terms:
        return f"TERMO:{record.equipment_terms[0].upper()}"
    return "NAO_IDENTIFICADO"


def build_equipment_summary(records: list[DocumentRecord]) -> list[dict[str, str | int]]:
    grouped = defaultdict(list)
    for record in records:
        grouped[equipment_key(record)].append(record)

    summaries = []
    for key, items in sorted(grouped.items()):
        doc_counter = Counter(item.document_type for item in items)
        expiries = [item.interpreted_latest_expiry for item in items if item.interpreted_latest_expiry]
        summaries.append(
            {
                "equipamento": key,
                "total_documentos": len(items),
                "tipos_documento": " | ".join(f"{doc_type}:{count}" for doc_type, count in sorted(doc_counter.items())),
                "codigos_encontrados": " | ".join(unique_sorted(code for item in items for code in item.equipment_codes)),
                "series_encontradas": " | ".join(unique_sorted(serial for item in items for serial in item.serial_numbers)),
                "fabricantes_fornecedores": " | ".join(unique_sorted(s for item in items for s in item.suppliers_manufacturers)),
                "ultimo_vencimento_identificado": max(expiries) if expiries else "",
            }
        )
    return summaries


def build_issues(records: list[DocumentRecord]) -> list[IssueRecord]:
    issues: list[IssueRecord] = []
    today = date.today()

    for record in records:
        key = equipment_key(record)
        if key == "NAO_IDENTIFICADO" and record.document_type not in {"contrato_cotacao", "nao_classificado"}:
            issues.append(IssueRecord(key, record.file_name, "Documento sem equipamento identificado", "medio", "Conferir documento e associar ao código correto do equipamento.", record.relative_path))
        if not record.text_extracted and record.extension in SUPPORTED_DOCUMENT_EXTENSIONS | IMAGE_EXTENSIONS:
            issues.append(IssueRecord(key, record.file_name, "Sem texto extraível", "medio", "Aplicar OCR ou revisar manualmente, pois informações críticas podem não ter sido lidas.", record.relative_path))
        if record.duplicate_group:
            issues.append(IssueRecord(key, record.file_name, f"Arquivo duplicado ({record.duplicate_group})", "baixo", "Manter a cópia oficial e arquivar/remover cópias redundantes conforme procedimento interno.", record.relative_path))
        if record.document_type in {"certificado_calibracao", "manutencao", "qualificacao", "verificacao"} and not record.dates_found:
            issues.append(IssueRecord(key, record.file_name, "Documento crítico sem data identificada", "alto", "Verificar manualmente a data de execução/emissão/vencimento.", record.relative_path))
        if record.document_type == "certificado_calibracao" and not record.expiry_dates:
            issues.append(IssueRecord(key, record.file_name, "Certificado sem vencimento identificado", "medio", "Conferir validade no certificado, POP ou plano metrológico.", record.relative_path))
        if record.interpreted_latest_expiry:
            expiry = parse_date(record.interpreted_latest_expiry)
            if expiry and expiry < today:
                issues.append(IssueRecord(key, record.file_name, f"Vencimento identificado no passado ({expiry.isoformat()})", "alto", "Confirmar se o equipamento está em uso e programar ação corretiva/preventiva.", record.relative_path))
        if record.result_status == "potencialmente_reprovado_ou_nao_conforme":
            issues.append(IssueRecord(key, record.file_name, "Resultado potencialmente reprovado/não conforme", "alto", "Verificar impacto, desvios e liberação de uso do equipamento.", record.relative_path))
        if record.possible_obsolete:
            issues.append(IssueRecord(key, record.file_name, "Documento possivelmente obsoleto", "baixo", "Confirmar versão vigente e mover para arquivo obsoleto se aplicável.", record.relative_path))

    return issues


def write_csv(path: Path, rows: list[dict], fieldnames: list[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if fieldnames is None:
        fieldnames = list(rows[0].keys()) if rows else []
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames, delimiter=";")
        writer.writeheader()
        for row in rows:
            normalized = {}
            for key in fieldnames:
                value = row.get(key, "")
                if isinstance(value, list):
                    value = " | ".join(value)
                normalized[key] = value
            writer.writerow(normalized)


def write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as stream:
        json.dump(payload, stream, ensure_ascii=False, indent=2)


def write_html_report(path: Path, records: list[DocumentRecord], equipment_summary: list[dict], issues: list[IssueRecord]) -> None:
    doc_counts = Counter(record.document_type for record in records)
    ext_counts = Counter(record.extension for record in records)
    risk_counts = Counter(issue.risk for issue in issues)
    no_text = sum(1 for record in records if not record.text_extracted)
    duplicated = sum(1 for record in records if record.duplicate_group)

    def table(headers: list[str], rows: list[list[object]]) -> str:
        head = "".join(f"<th>{html.escape(header)}</th>" for header in headers)
        body = "".join("<tr>" + "".join(f"<td>{html.escape(str(cell))}</td>" for cell in row) + "</tr>" for row in rows)
        return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"

    top_issues = sorted(issues, key=lambda item: {"alto": 0, "medio": 1, "baixo": 2}.get(item.risk, 3))[:50]
    content = f"""<!doctype html>
<html lang="pt-br">
<head>
  <meta charset="utf-8">
  <title>Resumo gerencial - Diagnóstico CQ</title>
  <style>
    body {{ font-family: Arial, sans-serif; margin: 32px; color: #1f2937; }}
    .cards {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 12px; }}
    .card {{ background: #f3f4f6; border-radius: 8px; padding: 16px; }}
    .number {{ font-size: 28px; font-weight: 700; }}
    table {{ border-collapse: collapse; width: 100%; margin: 16px 0 32px; }}
    th, td {{ border: 1px solid #d1d5db; padding: 8px; text-align: left; vertical-align: top; }}
    th {{ background: #e5e7eb; }}
    h1, h2 {{ color: #111827; }}
  </style>
</head>
<body>
  <h1>Resumo gerencial - Diagnóstico documental CQ</h1>
  <p>Gerado em {datetime.now().isoformat(timespec="seconds")}.</p>
  <div class="cards">
    <div class="card"><div>Total de arquivos</div><div class="number">{len(records)}</div></div>
    <div class="card"><div>Equipamentos/grupos</div><div class="number">{len(equipment_summary)}</div></div>
    <div class="card"><div>Pendências</div><div class="number">{len(issues)}</div></div>
    <div class="card"><div>Sem texto extraído</div><div class="number">{no_text}</div></div>
    <div class="card"><div>Duplicados exatos</div><div class="number">{duplicated}</div></div>
  </div>
  <h2>Documentos por tipo</h2>
  {table(["Tipo", "Quantidade"], [[k, v] for k, v in sorted(doc_counts.items())])}
  <h2>Arquivos por extensão</h2>
  {table(["Extensão", "Quantidade"], [[k, v] for k, v in sorted(ext_counts.items())])}
  <h2>Pendências por risco</h2>
  {table(["Risco", "Quantidade"], [[k, v] for k, v in sorted(risk_counts.items())])}
  <h2>Principais pendências</h2>
  {table(["Risco", "Equipamento", "Arquivo", "Pendência", "Ação sugerida"], [[i.risk, i.equipment, i.file_name, i.issue, i.suggested_action] for i in top_issues])}
</body>
</html>"""
    path.write_text(content, encoding="utf-8")


def generate_outputs(config: ScanConfig, records: list[DocumentRecord]) -> None:
    assign_duplicate_groups(records)
    equipment_summary = build_equipment_summary(records)
    issues = build_issues(records)
    record_dicts = [asdict(record) for record in records]
    issue_dicts = [asdict(issue) for issue in issues]

    config.output_dir.mkdir(parents=True, exist_ok=True)
    record_fields = [field.name for field in fields(DocumentRecord)]
    issue_fields = [field.name for field in fields(IssueRecord)]
    equipment_fields = [
        "equipamento",
        "total_documentos",
        "tipos_documento",
        "codigos_encontrados",
        "series_encontradas",
        "fabricantes_fornecedores",
        "ultimo_vencimento_identificado",
    ]

    write_csv(config.output_dir / "01_inventario_arquivos.csv", record_dicts, record_fields)
    write_csv(config.output_dir / "02_documentos_classificados.csv", record_dicts, record_fields)
    write_csv(config.output_dir / "03_equipamentos_identificados.csv", equipment_summary, equipment_fields)
    write_csv(config.output_dir / "04_pendencias.csv", issue_dicts, issue_fields)
    write_csv(config.output_dir / "05_duplicidades.csv", [row for row in record_dicts if row.get("duplicate_group")], record_fields)
    write_csv(config.output_dir / "06_arquivos_sem_texto.csv", [row for row in record_dicts if not row.get("text_extracted")], record_fields)
    write_json(config.output_dir / "inventario_completo.json", record_dicts)
    write_json(config.output_dir / "pendencias.json", issue_dicts)
    write_json(
        config.output_dir / "resumo.json",
        {
            "total_arquivos": len(records),
            "total_equipamentos_grupos": len(equipment_summary),
            "total_pendencias": len(issues),
            "por_tipo_documento": Counter(record.document_type for record in records),
            "por_extensao": Counter(record.extension for record in records),
            "por_risco": Counter(issue.risk for issue in issues),
        },
    )
    write_html_report(config.output_dir / "07_resumo_gerencial.html", records, equipment_summary, issues)


def run_scan(config: ScanConfig) -> list[DocumentRecord]:
    files = iter_files(config.root, config.include_all)
    records: list[DocumentRecord] = []
    print(f"Arquivos encontrados: {len(files)}")
    for index, path in enumerate(files, start=1):
        print(f"[{index}/{len(files)}] {path.relative_to(config.root)}")
        try:
            records.append(analyze_file(path, config))
        except Exception as exc:  # pragma: no cover - safety net for unexpected file issues
            stat = path.stat()
            records.append(
                DocumentRecord(
                    path=str(path),
                    relative_path=str(path.relative_to(config.root)),
                    folder=str(path.parent.relative_to(config.root)) if path.parent != config.root else ".",
                    file_name=path.name,
                    extension=path.suffix.lower() or "sem_extensao",
                    size_kb=round(stat.st_size / 1024, 2),
                    modified_at=datetime.fromtimestamp(stat.st_mtime).isoformat(timespec="seconds"),
                    sha256=file_hash(path),
                    text_extracted=False,
                    extraction_status=f"erro_inesperado:{exc}",
                    document_type="erro",
                    classification_confidence=0.0,
                )
            )
    generate_outputs(config, records)
    return records


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Diagnóstico documental para equipamentos do CQ.")
    parser.add_argument("pasta", help="Pasta raiz a ser varrida.")
    parser.add_argument("--saida", default="saida_cq", help="Diretório de saída. Padrão: saida_cq")
    parser.add_argument("--incluir-todos", action="store_true", help="Inclui extensões não suportadas no inventário.")
    parser.add_argument("--ocr", action="store_true", help="Ativa OCR opcional para imagens, se pytesseract/Pillow estiverem instalados.")
    parser.add_argument("--max-paginas-pdf", type=int, default=10, help="Máximo de páginas lidas por PDF. Padrão: 10")
    parser.add_argument("--max-linhas-xlsx", type=int, default=80, help="Máximo de linhas lidas por aba Excel. Padrão: 80")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    root = Path(args.pasta).expanduser().resolve()
    if not root.exists() or not root.is_dir():
        print(f"Pasta inválida: {root}", file=sys.stderr)
        return 2

    config = ScanConfig(
        root=root,
        output_dir=Path(args.saida).expanduser().resolve(),
        include_all=args.incluir_todos,
        enable_ocr=args.ocr,
        max_pdf_pages=args.max_paginas_pdf,
        max_xlsx_rows=args.max_linhas_xlsx,
    )
    records = run_scan(config)
    print("\nConcluído.")
    print(f"Arquivos analisados: {len(records)}")
    print(f"Saídas geradas em: {config.output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
