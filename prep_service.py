"""Read selected contract fields from a source workbook and export only results."""

from __future__ import annotations

import ctypes
import json
import math
import os
import posixpath
import re
import tempfile
from ctypes import wintypes
from datetime import date, datetime
from io import BytesIO
from pathlib import Path
from typing import Any
import unicodedata
from xml.etree import ElementTree

import msoffcrypto
from PIL import ImageFont
from openpyxl import Workbook, load_workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter


DEFAULT_COLUMNS = ["Client", "Product", "Model", "Service item", "合約原幣金額"]
FIXED_OUTPUT_COLUMNS = ["Number", "Remark", "Address"]
FIXED_COLUMN_WIDTHS = {"Number": 21, "Remark": 31, "Address": 91}
AMOUNT_SOURCE = "合約原幣金額"
AMOUNT_OUTPUT = "Total Amt$"


class PrepError(ValueError):
    pass


class _DataBlob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_ubyte))]


def _blob(data: bytes) -> tuple[_DataBlob, Any]:
    buffer = ctypes.create_string_buffer(data)
    return _DataBlob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_ubyte))), buffer


def _dpapi(data: bytes, *, decrypt: bool) -> bytes:
    crypt32 = ctypes.WinDLL("Crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("Kernel32", use_last_error=True)
    function = crypt32.CryptUnprotectData if decrypt else crypt32.CryptProtectData
    function.argtypes = [
        ctypes.POINTER(_DataBlob), ctypes.c_void_p, ctypes.POINTER(_DataBlob),
        ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(_DataBlob)
    ]
    function.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p
    source, backing = _blob(data)
    result = _DataBlob()
    if not function(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(result)):
        raise OSError(ctypes.get_last_error(), "Windows 密碼保護失敗")
    try:
        return ctypes.string_at(result.pbData, result.cbData)
    finally:
        kernel32.LocalFree(result.pbData)


def default_settings_path() -> Path:
    root = Path(os.environ.get("APPDATA", str(Path.home()))) / "PerfectlinkInvoice"
    return root / "prep_settings.json"


def load_settings(path: Path | None = None) -> dict[str, Any]:
    path = path or default_settings_path()
    defaults: dict[str, Any] = {"source_path": "", "password": "", "columns": list(DEFAULT_COLUMNS)}
    if not path.exists():
        return defaults
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
        password = _dpapi(bytes.fromhex(saved.get("password_dpapi", "")), decrypt=True).decode("utf-8") if saved.get("password_dpapi") else ""
        columns = saved.get("columns")
        if not isinstance(columns, list) or not all(isinstance(item, str) for item in columns):
            columns = list(DEFAULT_COLUMNS)
        return {"source_path": str(saved.get("source_path", "")), "password": password, "columns": columns}
    except (OSError, ValueError, TypeError, UnicodeError):
        return defaults


def save_settings(source_path: str, password: str, columns: list[str], path: Path | None = None) -> None:
    path = path or default_settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "source_path": source_path,
        "password_dpapi": _dpapi(password.encode("utf-8"), decrypt=False).hex() if password else "",
        "columns": columns,
    }
    temporary = path.with_suffix(".tmp")
    try:
        temporary.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _open_workbook(source_path: str, password: str):
    path = Path(source_path)
    if not path.is_file():
        raise PrepError("找不到來源 Excel 檔案，請重新選擇。")
    if path.suffix.lower() != ".xlsx":
        raise PrepError("來源檔必須是 .xlsx 格式。")
    decrypted: BytesIO | None = None
    try:
        with path.open("rb") as source:
            office = msoffcrypto.OfficeFile(source)
            if office.is_encrypted():
                if not password:
                    raise PrepError("請輸入來源檔的開啟密碼。")
                office.load_key(password=password)
                decrypted = BytesIO()
                office.decrypt(decrypted)
                decrypted.seek(0)
        workbook = load_workbook(decrypted if decrypted is not None else path, read_only=True, data_only=True)
        return workbook, decrypted
    except PrepError:
        if decrypted is not None:
            decrypted.close()
        raise
    except Exception as exc:
        if decrypted is not None:
            decrypted.close()
        raise PrepError("來源檔無法開啟；請確認檔案格式及密碼。") from exc


def _normalize_header(value: Any) -> str:
    return " ".join(unicodedata.normalize("NFKC", str(value or "")).split()).casefold()


def _contract_key(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return unicodedata.normalize("NFKC", str(value)).strip().casefold()


def parse_contracts(text: str) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in text.replace("\r", "\n").replace("\t", "\n").split("\n"):
        contract = value.strip()
        key = _contract_key(contract)
        if key and key not in seen:
            seen.add(key)
            result.append(contract)
    return result


def inspect_source(source_path: str, password: str) -> dict[str, Any]:
    workbook, decrypted = _open_workbook(source_path, password)
    try:
        if not workbook.worksheets:
            raise PrepError("來源檔沒有工作表。")
        header = next(workbook.worksheets[0].iter_rows(min_row=1, max_row=1, values_only=True), ())
        columns = [str(value).strip() for value in header if value is not None and str(value).strip()]
        if "Contract No" not in columns:
            raise PrepError("來源檔找不到 Contract No 欄位。")
        return {"columns": columns, "sheet_count": len(workbook.worksheets)}
    finally:
        workbook.close()
        if decrypted is not None:
            decrypted.close()


def _output_name(source_name: str) -> str:
    return AMOUNT_OUTPUT if source_name == AMOUNT_SOURCE else source_name


def validate_columns(selected_columns: list[str], available: list[str]) -> list[str]:
    if not isinstance(selected_columns, list):
        raise PrepError("請選擇來源欄位。")
    selected = [str(value).strip() for value in selected_columns]
    if not selected or any(not value for value in selected):
        raise PrepError("請選擇至少一個有效的來源欄位。")
    if len(selected) != len(set(selected)):
        raise PrepError("來源欄位不可重複。")
    if any(value not in available for value in selected):
        raise PrepError("來源檔缺少選取的欄位；請重新檢查來源檔或欄位設定。")
    if any(_output_name(value) in FIXED_OUTPUT_COLUMNS + ["Contract No"] for value in selected):
        raise PrepError("Number、Remark、Address 和 Contract No 為固定匯出欄位，不須重複選取。")
    if len({_output_name(value) for value in selected}) != len(selected):
        raise PrepError("來源欄位對應到重複的匯出欄名。")
    return selected


def _json_value(value: Any) -> str | int | float | None:
    if value is None:
        return None
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, (int, float, str)):
        return value
    return str(value)


def _display_width(value: Any) -> int:
    if value is None:
        return 0
    lines = str(value).splitlines() or [""]
    return max(
        sum(2 if unicodedata.east_asian_width(char) in ("F", "W") else 1 for char in line)
        for line in lines
    )


def _single_line(value: Any) -> Any:
    if isinstance(value, str):
        return re.sub(r"[\r\n]+", " ", value).strip()
    return value


def _fit_column_width(values: list[Any]) -> float:
    longest = max(_display_width(value) for value in values)
    try:
        font = ImageFont.truetype(r"C:\Windows\Fonts\arial.ttf", 15)
        pixels = max(
            font.getlength(line)
            for value in values if value is not None
            for line in (str(value).splitlines() or [""])
        )
        measured = math.ceil(pixels / 7) + 6
    except (OSError, ValueError):
        measured = 0
    return min(255, max(8, longest + 6, measured))


def _selected_comments(archive, worksheet_path: str, selected_cells: dict[str, tuple[dict, str]]) -> None:
    """Read only comments attached to requested cells from the workbook archive."""
    if not selected_cells:
        return
    folder, filename = posixpath.split(worksheet_path)
    relations_path = posixpath.join(folder, "_rels", filename + ".rels")
    names = set(archive.namelist())
    if relations_path not in names:
        return
    relationships = ElementTree.fromstring(archive.read(relations_path))
    for relation in relationships:
        if not relation.attrib.get("Type", "").endswith("/comments"):
            continue
        target = relation.attrib.get("Target", "")
        if relation.attrib.get("TargetMode") == "External" or not target:
            continue
        comments_path = (target.lstrip("/") if target.startswith("/") else
                         posixpath.normpath(posixpath.join(folder, target)))
        if comments_path not in names:
            raise PrepError("來源檔的儲存格註備不完整，無法安全擷取。")
        authors: list[str] = []
        with archive.open(comments_path) as xml:
            for _, element in ElementTree.iterparse(xml, events=("end",)):
                kind = element.tag.rsplit("}", 1)[-1]
                if kind == "author":
                    authors.append(element.text or "")
                elif kind == "comment":
                    selected = selected_cells.get(element.attrib.get("ref", ""))
                    if selected is not None:
                        destination, output_name = selected
                        author_id = int(element.attrib.get("authorId", "0"))
                        text = "".join(
                            node.text or "" for node in element.iter()
                            if node.tag.rsplit("}", 1)[-1] == "t"
                        )
                        destination[output_name] = {
                            "text": text,
                            "author": authors[author_id] if 0 <= author_id < len(authors) else "",
                        }
                    element.clear()


def extract_contracts(source_path: str, password: str, selected_columns: list[str], contract_text: str) -> dict[str, Any]:
    requested = parse_contracts(contract_text)
    if not requested:
        raise PrepError("請輸入至少一筆 Contract No。")
    workbook, decrypted = _open_workbook(source_path, password)
    try:
        header = next(workbook.worksheets[0].iter_rows(min_row=1, max_row=1, values_only=True), ())
        available = [str(value).strip() for value in header if value is not None and str(value).strip()]
        selected = validate_columns(selected_columns, available)
        wanted = {_contract_key(value) for value in requested}
        found: set[str] = set()
        entries: list[tuple[dict[str, Any], dict[str, dict[str, str]]]] = []
        for sheet in workbook.worksheets:
            iterator = sheet.iter_rows(values_only=True)
            headers = next(iterator, ())
            positions = {_normalize_header(value): index for index, value in enumerate(headers) if value is not None}
            contract_index = positions.get(_normalize_header("Contract No"))
            selected_positions = {name: positions.get(_normalize_header(name)) for name in selected}
            if contract_index is None or any(index is None for index in selected_positions.values()):
                raise PrepError(f"工作表「{sheet.title}」缺少必要欄位。")
            selected_cells: dict[str, tuple[dict, str]] = {}
            for source_row, raw in enumerate(iterator, start=2):
                if contract_index >= len(raw):
                    continue
                key = _contract_key(raw[contract_index])
                if key not in wanted:
                    continue
                found.add(key)
                record: dict[str, Any] = {"Contract No": _json_value(raw[contract_index])}
                for name, index in selected_positions.items():
                    record[_output_name(name)] = _json_value(raw[index]) if index < len(raw) else None
                comments: dict[str, dict[str, str]] = {}
                entries.append((record, comments))
                selected_cells[f"{get_column_letter(contract_index + 1)}{source_row}"] = (comments, "Contract No")
                for name, index in selected_positions.items():
                    selected_cells[f"{get_column_letter(index + 1)}{source_row}"] = (comments, _output_name(name))
            _selected_comments(workbook._archive, sheet._worksheet_path, selected_cells)
        if not entries:
            raise PrepError("指定的 Contract No 在來源檔中沒有找到資料。")
        request_order = {_contract_key(value): index for index, value in enumerate(requested)}
        entries.sort(key=lambda entry: request_order[_contract_key(entry[0]["Contract No"])])
        headers = ["Contract No"] + [_output_name(name) for name in selected] + FIXED_OUTPUT_COLUMNS
        return {
            "headers": headers,
            "rows": [record for record, _ in entries],
            "notes": [
                {"row": row, "column": column, **note}
                for row, (_, comments) in enumerate(entries)
                for column, note in comments.items()
            ],
            "not_found": [value for value in requested if _contract_key(value) not in found],
            "matched_contracts": len(found),
        }
    finally:
        workbook.close()
        if decrypted is not None:
            decrypted.close()


def _merge_contract_columns(sheet, headers: list[str]) -> None:
    if "Contract No" not in headers:
        raise PrepError("匯出資料缺少 Contract No 欄位。")
    contract_column = headers.index("Contract No") + 1
    merge_columns = [(name, headers.index(name) + 1) for name in
                     (AMOUNT_OUTPUT, "Number", "Remark", "Address") if name in headers]
    planned: list[tuple[int, int, int, Any]] = []
    first = 2
    while first <= sheet.max_row:
        contract = _contract_key(sheet.cell(first, contract_column).value)
        last = first
        while (last + 1 <= sheet.max_row and contract and
               _contract_key(sheet.cell(last + 1, contract_column).value) == contract):
            last += 1
        if last > first:
            for name, column in merge_columns:
                values = [
                    sheet.cell(row, column).value for row in range(first, last + 1)
                    if sheet.cell(row, column).value not in (None, "")
                ]
                if len({str(value) for value in values}) > 1:
                    raise PrepError(f"Contract No {sheet.cell(first, contract_column).value} 的 {name} 有不同數值，無法安全合併。")
                planned.append((first, last, column, values[0] if values else None))
        first = last + 1
    for first, last, column, value in planned:
        sheet.cell(first, column).value = value
        sheet.merge_cells(start_row=first, end_row=last, start_column=column, end_column=column)


def export_results(result: dict[str, Any], destination: str) -> str:
    headers = result["headers"]
    rows = result["rows"]
    if not rows:
        raise PrepError("尚無可匯出的擷取結果。")
    workbook = Workbook(write_only=False)
    temporary_path: Path | None = None
    try:
        sheet = workbook.active
        sheet.title = "請款明細"
        sheet.append(headers)
        for record in rows:
            sheet.append([
                _single_line(record.get(header)) if header in ("Contract No", "Model") else record.get(header)
                for header in headers
            ])
        border = Border(*(Side(style="thin", color="758CA3") for _ in range(4)))
        nowrap_columns = {get_column_letter(headers.index(name) + 1) for name in ("Contract No", "Model") if name in headers}
        for row in sheet.iter_rows():
            for cell in row:
                cell.border = border
                cell.alignment = Alignment(
                    horizontal="center", vertical="center",
                    wrap_text=cell.column_letter not in nowrap_columns,
                )
                cell.font = Font(name="Arial", size=11, bold=cell.row == 1)
                if isinstance(cell.value, str) and cell.value.startswith("="):
                    cell.data_type = "s"
                if cell.row == 1:
                    cell.fill = PatternFill("solid", fgColor="DDEBF7")
        _merge_contract_columns(sheet, headers)
        for note in result.get("notes", []):
            if note["column"] not in headers or not 0 <= note["row"] < len(rows):
                raise PrepError("擷取註備與匯出資料不一致。")
            row_number = note["row"] + 2
            column_number = headers.index(note["column"]) + 1
            for merged in sheet.merged_cells.ranges:
                if (merged.min_row <= row_number <= merged.max_row and
                    merged.min_col <= column_number <= merged.max_col):
                    row_number, column_number = merged.min_row, merged.min_col
                    break
            cell = sheet.cell(row_number, column_number)
            text = str(note["text"])
            author = str(note["author"])
            if cell.comment is not None:
                text = cell.comment.text + "\n\n" + text
                author = cell.comment.author or author
            cell.comment = Comment(text, author)
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
        for index, name in enumerate(headers, 1):
            values = [row[index - 1] for row in sheet.iter_rows(values_only=True)]
            sheet.column_dimensions[get_column_letter(index)].width = (
                FIXED_COLUMN_WIDTHS[name] if name in FIXED_COLUMN_WIDTHS else _fit_column_width(values)
            )
        target = Path(destination)
        if target.suffix.lower() != ".xlsx":
            target = target.with_suffix(".xlsx")
        with tempfile.NamedTemporaryFile(dir=target.parent, suffix=".xlsx", delete=False) as temporary:
            temporary_path = Path(temporary.name)
        workbook.save(temporary_path)
        os.replace(temporary_path, target)
        return str(target)
    finally:
        workbook.close()
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
