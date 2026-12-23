import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import webview
from openpyxl import Workbook, load_workbook
from openpyxl.comments import Comment

from desktop_app import UpdateBridge
from prep_service import (
    DEFAULT_COLUMNS,
    PrepError,
    export_results,
    extract_contracts,
    load_settings,
    save_settings,
)


def make_source(
    path: Path, *, amount: float = 123.456, extra_rows: int = 0,
    client: str = "Client A", model: str = "Model C"
) -> None:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "2026-Jul"
    sheet.append(["Contract No", *DEFAULT_COLUMNS, "RAW PRIVATE"])
    sheet.append(["C001", client, "Product B", model, "Service D", amount, "do not save"])
    for index in range(extra_rows):
        sheet.append([f"X{index:05d}", "Other", "Other", "Other", "Other", 99, "do not save"])
    workbook.save(path)
    workbook.close()


class PrepServiceTests(unittest.TestCase):
    def test_selected_cell_notes_follow_contract_order_and_survive_source_removal(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.xlsx"
            output = root / "notes.xlsx"
            make_source(source)
            workbook = load_workbook(source)
            sheet = workbook.active
            sheet.append(["C002", "Client 2", "Product 2", "Model 2", "Service 2", 25, "private"])
            sheet["A2"].comment = Comment("Contract instruction", "Sales")
            sheet["D2"].comment = Comment("Model instruction", "Engineer")
            sheet["F2"].comment = Comment("Amount instruction", "Finance")
            sheet["G2"].comment = Comment("Do not copy", "Private")
            sheet["E3"].comment = Comment("Second contract note", "Service")
            workbook.save(source)
            workbook.close()

            result = extract_contracts(str(source), "", DEFAULT_COLUMNS, "C002\nC001")
            self.assertEqual([row["Contract No"] for row in result["rows"]], ["C002", "C001"])
            self.assertEqual(
                {(note["row"], note["column"]) for note in result["notes"]},
                {(0, "Service item"), (1, "Contract No"), (1, "Model"), (1, "Total Amt$")},
            )
            self.assertNotIn("Do not copy", str(result))
            source.unlink()
            export_results(result, str(output))
            exported = load_workbook(output)
            try:
                target = exported.active
                self.assertEqual((target["E2"].comment.text, target["E2"].comment.author),
                                 ("Second contract note", "Service"))
                self.assertEqual((target["A3"].comment.text, target["A3"].comment.author),
                                 ("Contract instruction", "Sales"))
                self.assertEqual((target["D3"].comment.text, target["D3"].comment.author),
                                 ("Model instruction", "Engineer"))
                self.assertEqual((target["F3"].comment.text, target["F3"].comment.author),
                                 ("Amount instruction", "Finance"))
                self.assertIsNone(target["G3"].comment)
            finally:
                exported.close()

    def test_only_selected_data_is_exported_with_full_precision_and_borders(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.xlsx"
            output = root / "output.xlsx"
            make_source(
                source, extra_rows=500,
                client="Very long client name that exceeds 28 characters",
                model="Long model number ABCDEFGHIJKLMNOPQRSTUVWXYZ\nVersion 2",
            )
            source_hash = hashlib.sha256(source.read_bytes()).hexdigest()
            result = extract_contracts(str(source), "", DEFAULT_COLUMNS, "C001\nC001")
            self.assertEqual(result["matched_contracts"], 1)
            self.assertEqual(len(result["rows"]), 1)
            self.assertEqual(result["rows"][0]["Total Amt$"], 123.456)
            self.assertNotIn("RAW PRIVATE", result["headers"])
            export_results(result, str(output))
            workbook = load_workbook(output)
            sheet = workbook.active
            self.assertEqual(sheet.max_row, 2)
            self.assertEqual(
                [cell.value for cell in sheet[1]],
                ["Contract No", "Client", "Product", "Model", "Service item", "Total Amt$", "Number", "Remark", "Address"],
            )
            self.assertEqual(sheet["F2"].value, 123.456)
            self.assertIsNone(sheet["G2"].value)
            self.assertTrue(all(cell.border.left.style == "thin" for row in sheet for cell in row))
            self.assertTrue(all(cell.font.name == "Arial" and cell.alignment.horizontal == "center" for row in sheet for cell in row))
            self.assertGreater(sheet.column_dimensions["B"].width, 28)
            self.assertEqual(sheet["D2"].value, "Long model number ABCDEFGHIJKLMNOPQRSTUVWXYZ Version 2")
            self.assertFalse(sheet["A2"].alignment.wrap_text)
            self.assertFalse(sheet["D2"].alignment.wrap_text)
            self.assertGreater(sheet.column_dimensions["D"].width, 50)
            self.assertEqual(sheet.column_dimensions["G"].width, 21)
            self.assertEqual(sheet.column_dimensions["H"].width, 31)
            self.assertEqual(sheet.column_dimensions["I"].width, 91)
            workbook.close()
            self.assertLess(output.stat().st_size, source.stat().st_size)
            self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(), source_hash)

    def test_failed_reimport_keeps_existing_result_and_removed_source_can_still_export(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.xlsx"
            output = root / "output.xlsx"
            make_source(source)
            bridge = UpdateBridge()
            with patch.dict(os.environ, {"APPDATA": directory}):
                first = bridge.prep_extract(str(source), "", DEFAULT_COLUMNS, "C001")
                self.assertTrue(first["ok"])
                repeated = bridge.prep_extract(str(source), "", DEFAULT_COLUMNS, "C001")
                self.assertTrue(repeated["ok"])
                self.assertEqual(len(bridge._prep_result["rows"]), 1)
                saved = bridge._prep_result
                failed = bridge.prep_extract(str(source), "", DEFAULT_COLUMNS, "MISSING")
                self.assertFalse(failed["ok"])
                self.assertIs(bridge._prep_result, saved)
            source.unlink()
            export_results(saved, str(output))
            self.assertTrue(output.is_file())

    def test_settings_contain_no_plain_password_or_source_rows(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.json"
            save_settings("source.xlsx", "test-secret", DEFAULT_COLUMNS, path)
            raw = path.read_text(encoding="utf-8")
            self.assertNotIn("test-secret", raw)
            self.assertNotIn("Client A", raw)
            self.assertEqual(load_settings(path)["password"], "test-secret")
            self.assertEqual(set(json.loads(raw)), {"source_path", "password_dpapi", "columns"})

    def test_new_bridge_starts_with_empty_results(self):
        self.assertIsNone(UpdateBridge()._prep_result)

    def test_multirow_contract_merges_amount_and_three_extra_columns(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "merged.xlsx"
            headers = ["Contract No", "Client", "Product", "Model", "Service item", "Total Amt$", "Number", "Remark", "Address"]
            rows = [
                {"Contract No": "C001", "Model": "A", "Service item": "First", "Total Amt$": 2100},
                {"Contract No": "C001", "Model": "B", "Service item": "Second", "Total Amt$": None},
                {"Contract No": "C002", "Model": "C", "Service item": "Other", "Total Amt$": 3000},
            ]
            export_results({"headers": headers, "rows": rows}, str(output))
            workbook = load_workbook(output)
            sheet = workbook.active
            self.assertEqual(
                {str(item) for item in sheet.merged_cells.ranges},
                {"F2:F3", "G2:G3", "H2:H3", "I2:I3"},
            )
            self.assertEqual(sheet["F2"].value, 2100)
            self.assertEqual(sheet["D3"].value, "B")
            self.assertEqual(sheet["E3"].value, "Second")
            self.assertEqual(sheet["F2"].alignment.vertical, "center")
            workbook.close()

    def test_conflicting_amounts_do_not_replace_existing_export(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "existing.xlsx"
            output.write_bytes(b"existing valid file")
            result = {
                "headers": ["Contract No", "Total Amt$", "Number", "Remark", "Address"],
                "rows": [
                    {"Contract No": "C001", "Total Amt$": 2100},
                    {"Contract No": "C001", "Total Amt$": 2200},
                ],
            }
            with self.assertRaises(PrepError):
                export_results(result, str(output))
            self.assertEqual(output.read_bytes(), b"existing valid file")

    def test_matches_are_grouped_by_requested_contract(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source.xlsx"
            make_source(source)
            workbook = load_workbook(source)
            sheet = workbook.active
            sheet.append(["C002", "Other", "Other", "M2", "Other", 50, "private"])
            sheet.append(["C001", "Client A", "Product B", "M3", "Service 2", None, "private"])
            workbook.save(source)
            workbook.close()
            result = extract_contracts(str(source), "", DEFAULT_COLUMNS, "C001\nC002")
            self.assertEqual([row["Contract No"] for row in result["rows"]], ["C001", "C001", "C002"])

    def test_source_picker_lists_folder_then_selects_path_without_opening_workbook(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            (folder / "source.xlsx").write_bytes(b"not opened")
            (folder / "~$temporary.xlsx").write_bytes(b"ignore")
            (folder / "other.txt").write_bytes(b"ignore")

            class FakeWindow:
                def __init__(self):
                    self.calls = []

                def create_file_dialog(self, dialog_type, **kwargs):
                    self.calls.append(dialog_type)
                    return (directory,)

            bridge = UpdateBridge()
            bridge._window = FakeWindow()
            with patch("desktop_app.inspect_source") as read_source:
                listing = bridge.prep_choose_source()
                selected = bridge.prep_select_source(directory, "source.xlsx")
                read_source.assert_not_called()
            self.assertEqual(bridge._window.calls, [webview.FileDialog.FOLDER])
            self.assertEqual(listing["files"], ["source.xlsx"])
            self.assertEqual(selected["path"], str((folder / "source.xlsx").resolve()))
            self.assertFalse(bridge.prep_select_source(directory, "../other.xlsx")["ok"])

    def test_export_dialog_uses_dated_filename(self):
        with tempfile.TemporaryDirectory() as directory:
            destination = str(Path(directory) / "selected.xlsx")

            class FakeWindow:
                def create_file_dialog(self, dialog_type, **kwargs):
                    self.dialog_type = dialog_type
                    self.filename = kwargs["save_filename"]
                    return (destination,)

            bridge = UpdateBridge()
            bridge._window = FakeWindow()
            bridge._prep_result = {"headers": ["Contract No"], "rows": [{"Contract No": "C001"}]}
            with patch("desktop_app.os.startfile") as open_export:
                self.assertTrue(bridge.prep_export()["ok"])
                open_export.assert_called_once_with(destination)
            self.assertEqual(bridge._window.dialog_type, webview.FileDialog.SAVE)
            self.assertRegex(bridge._window.filename, r"^合約資料擷取\d{4}\.xlsx$")

if __name__ == "__main__":
    unittest.main()
