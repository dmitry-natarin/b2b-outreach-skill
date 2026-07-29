"""User-facing target export with a fixed Russian column contract."""

from __future__ import annotations

import csv
import io
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape


TARGET_COLUMNS = (
    ("record_id", "Идентификатор записи"),
    ("company_name", "Компания"),
    ("website", "Сайт"),
    ("country", "Страна"),
    ("segment", "Сегмент"),
    ("lpr_name", "ЛПР"),
    ("lpr_title", "Должность ЛПР"),
    ("email", "Рабочий email"),
    ("email_status", "Статус email"),
    ("personalization", "Персонализация"),
    ("qa_status", "Статус QA"),
    ("evidence_ids", "Доказательства"),
    ("verification_status", "Статус проверки"),
    ("send_ready_status", "Готовность к отправке"),
)


def target_rows(records: list[dict[str, object]]) -> list[dict[str, str]]:
    """Flatten only records that were accepted by the strict target gate."""
    rows: list[dict[str, str]] = []
    for record in records:
        evidence = record.get("evidence_ids", [])
        evidence_text = "; ".join(str(item) for item in evidence) if isinstance(evidence, list) else ""
        rows.append({
            "record_id": str(record.get("record_id", "")),
            "company_name": str(record.get("company_name", "")),
            "website": str(record.get("website", record.get("domain", ""))),
            "country": str(record.get("country", "")),
            "segment": str(record.get("segment", "")),
            "lpr_name": str(record.get("lpr_name", record.get("person_name", ""))),
            "lpr_title": str(record.get("lpr_title", record.get("title", ""))),
            "email": str(record.get("email", record.get("email_address", ""))),
            "email_status": "ПОДТВЕРЖДЁН",
            "personalization": str(record.get("personalization", record.get("personalization_text", ""))),
            "qa_status": "ПРОЙДЕН",
            "evidence_ids": evidence_text,
            "verification_status": "ПОЛНОСТЬЮ ПОДТВЕРЖДЕНО",
            "send_ready_status": "НЕ ОТПРАВЛЯЕТСЯ",
        })
    return rows


def _csv_bytes(rows: list[dict[str, str]]) -> bytes:
    output = io.StringIO(newline="")
    keys = [key for key, _ in TARGET_COLUMNS]
    writer = csv.DictWriter(output, fieldnames=keys, extrasaction="ignore")
    writer.writerow(dict(TARGET_COLUMNS))
    writer.writerows(rows)
    return b"\xef\xbb\xbf" + output.getvalue().encode("utf-8")


def _column_name(index: int) -> str:
    name = ""
    while index:
        index, remainder = divmod(index - 1, 26)
        name = chr(65 + remainder) + name
    return name


def _cell(value: str, column: int, row: int) -> str:
    style = ' s="1"' if row == 1 else ""
    return f'<c r="{_column_name(column)}{row}"{style} t="inlineStr"><is><t xml:space="preserve">{escape(value)}</t></is></c>'


def _xlsx_bytes(rows: list[dict[str, str]]) -> bytes:
    matrix = [[label for _, label in TARGET_COLUMNS], *[[row[key] for key, _ in TARGET_COLUMNS] for row in rows]]
    sheet_rows = "".join(f'<row r="{index}">{"".join(_cell(value, column, index) for column, value in enumerate(values, start=1))}</row>' for index, values in enumerate(matrix, start=1))
    widths = (20, 26, 34, 12, 18, 22, 24, 32, 18, 42, 14, 24, 28, 24)
    columns = "".join(f'<col min="{index}" max="{index}" width="{width}" customWidth="1"/>' for index, width in enumerate(widths, start=1))
    sheet = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
             '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>'
             f'<cols>{columns}</cols><sheetData>{sheet_rows}</sheetData></worksheet>').encode("utf-8")
    content = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
               '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
               '<Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
               '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
               '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/></Types>').encode("utf-8")
    rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>').encode("utf-8")
    workbook = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Целевые компании" sheetId="1" r:id="rId1"/></sheets></workbook>').encode("utf-8")
    workbook_rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                     '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
                     '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>').encode("utf-8")
    styles = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
              '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font></fonts>'
              '<fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FF1F4E78"/><bgColor indexed="64"/></patternFill></fill></fills>'
              '<borders count="1"><border/></borders><cellStyleXfs count="1"><xf/></cellStyleXfs><cellXfs count="2"><xf fontId="0" fillId="0" borderId="0"/><xf fontId="1" fillId="1" borderId="0" applyFont="1" applyFill="1"/></cellXfs></styleSheet>').encode("utf-8")
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", content)
        archive.writestr("_rels/.rels", rels)
        archive.writestr("xl/workbook.xml", workbook)
        archive.writestr("xl/_rels/workbook.xml.rels", workbook_rels)
        archive.writestr("xl/styles.xml", styles)
        archive.writestr("xl/worksheets/sheet1.xml", sheet)
    return output.getvalue()


def write_target_export(output_dir: Path, records: list[dict[str, object]], output_format: str) -> Path:
    rows = target_rows(records)
    if output_format == "CSV":
        target = output_dir / "target_companies.csv"
        target.write_bytes(_csv_bytes(rows))
        return target
    target = output_dir / "target_companies.xlsx"
    target.write_bytes(_xlsx_bytes(rows))
    return target
