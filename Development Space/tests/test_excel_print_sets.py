import importlib.util
import os
import pathlib
import shutil
import tempfile
import unittest
import zipfile


MODULE_PATH = (
    pathlib.Path(__file__).resolve().parents[2]
    / "lib"
    / "easybim"
    / "excel_print_sets.py"
)

PRINT_SETS_PATH = (
    pathlib.Path(__file__).resolve().parents[2]
    / "lib"
    / "easybim"
    / "print_sets.py"
)


def _load_module():
    spec = importlib.util.spec_from_file_location(
        "excel_print_sets",
        str(MODULE_PATH)
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _load_print_sets_module():
    spec = importlib.util.spec_from_file_location(
        "print_sets",
        str(PRINT_SETS_PATH)
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _FakeSheet(object):
    def __init__(self, number, name, revision_ids=None, printable=True):
        self.SheetNumber = number
        self.Name = name
        self._revision_ids = list(revision_ids or [])
        self.CanBePrinted = printable

    def GetAllRevisionIds(self):
        return list(self._revision_ids)


class _FakeElementId(object):
    def __init__(self, value):
        self.IntegerValue = value


def _write_test_xlsx(path):
    files = {
        "[Content_Types].xml": (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            '<Override PartName="/xl/sharedStrings.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"/>'
            "</Types>"
        ),
        "_rels/.rels": (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
            "</Relationships>"
        ),
        "xl/_rels/workbook.xml.rels": (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/sharedStrings" Target="sharedStrings.xml"/>'
            "</Relationships>"
        ),
        "xl/workbook.xml": (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            '<sheets><sheet name="Visible" sheetId="1" r:id="rId1"/></sheets>'
            "</workbook>"
        ),
        "xl/sharedStrings.xml": (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" count="8" uniqueCount="8">'
            "<si><t>A001</t></si><si><t>ignored</t></si><si><t>First</t></si>"
            "<si><t>A002</t></si><si><t>hidden</t></si><si><t>Hidden Row</t></si>"
            "<si><t>A003</t></si><si><t>Third</t></si>"
            "</sst>"
        ),
        "xl/worksheets/sheet1.xml": (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            '<cols><col min="2" max="2" hidden="1"/></cols>'
            "<sheetData>"
            '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c><c r="C1" t="s"><v>2</v></c></row>'
            '<row r="2" hidden="1"><c r="A2" t="s"><v>3</v></c><c r="B2" t="s"><v>4</v></c><c r="C2" t="s"><v>5</v></c></row>'
            '<row r="3"><c r="A3" t="s"><v>6</v></c><c r="C3" t="s"><v>7</v></c></row>'
            "</sheetData>"
            "</worksheet>"
        ),
    }
    with zipfile.ZipFile(path, "w") as workbook:
        for name, data in files.items():
            workbook.writestr(name, data)


class ExcelPrintSetsTests(unittest.TestCase):
    def test_default_print_set_name_uses_excel_file_basename(self):
        module = _load_module()

        name = module.default_print_set_name_from_path(
            os.path.join("/tmp", "A0 Sheet Issue Set.xlsm")
        )

        self.assertEqual(name, "A0 Sheet Issue Set")

    def test_normalize_key_handles_excel_spacing_and_dash_issues(self):
        module = _load_module()

        left = module.normalize_key(
            " A101\u00a0  Mechanical\u200b\u2013Plan "
        )
        right = module.normalize_key("a101 mechanical-plan")

        self.assertEqual(left, right)

    def test_validate_rows_keeps_final_rows_in_excel_order(self):
        module = _load_module()
        rows = [
            module.ExcelImportRow(1, "A003", "Third Floor"),
            module.ExcelImportRow(2, " A001\u00a0", "First  Floor"),
            module.ExcelImportRow(3, "A002", "Second \u2013 Floor"),
        ]
        sheets = [
            _FakeSheet("A001", "First Floor"),
            _FakeSheet("A002", "Second - Floor"),
            _FakeSheet("A003", "Third Floor"),
        ]

        result = module.ExcelPrintSetSession(rows, sheets).validate()

        self.assertEqual(result.number_discrepancies, [])
        self.assertEqual(result.name_discrepancies, [])
        self.assertEqual(
            [row.number for row in result.final_rows],
            ["A003", "A001", "A002"]
        )
        self.assertEqual([row.index for row in result.final_rows], [1, 2, 3])

    def test_matched_name_discrepancies_block_loading_without_flagging_duplicates(self):
        module = _load_module()
        rows = [
            module.ExcelImportRow(1, "A001", "Details"),
            module.ExcelImportRow(2, "A002", "Details"),
            module.ExcelImportRow(3, "A003", "Detail A"),
            module.ExcelImportRow(4, "A004", ""),
            module.ExcelImportRow(5, "A999", "Missing"),
        ]
        sheets = [
            _FakeSheet("A001", "Details"),
            _FakeSheet("A002", "Details"),
            _FakeSheet("A003", "Detail B"),
            _FakeSheet("A004", "Detail C"),
        ]
        session = module.ExcelPrintSetSession(rows, sheets)

        result = session.validate()
        self.assertFalse(result.can_continue)
        self.assertEqual(
            [row.reason for row in result.number_discrepancies],
            ["Sheet number was not found in the model."]
        )
        self.assertEqual(
            [row.reason for row in result.name_discrepancies],
            [
                "Sheet name does not match the model sheet name.",
                "Sheet name does not match the model sheet name.",
            ]
        )
        self.assertEqual(
            [(row.excel_name, row.revit_name)
             for row in result.name_discrepancies],
            [("Detail A", "Detail B"), ("", "Detail C")]
        )
        self.assertTrue(result.name_discrepancies[0].can_rename)
        self.assertFalse(result.name_discrepancies[0].is_selected)
        self.assertFalse(result.name_discrepancies[1].can_rename)
        self.assertFalse(result.name_discrepancies[1].is_selected)
        self.assertEqual(
            [row.number for row in result.final_rows], ["A001", "A002"])

        self.assertFalse(hasattr(session, "skip_number_discrepancies"))
        self.assertFalse(hasattr(session, "skip_name_discrepancies"))
        self.assertFalse(result.can_continue)
        self.assertEqual(
            [row.number for row in result.final_rows], ["A001", "A002"])

    def test_duplicate_excel_sheet_numbers_are_number_discrepancies(self):
        module = _load_module()
        rows = [
            module.ExcelImportRow(1, "A001", "First"),
            module.ExcelImportRow(2, "A001 ", "First"),
            module.ExcelImportRow(3, "A002", "Second"),
        ]
        sheets = [
            _FakeSheet("A001", "First"),
            _FakeSheet("A002", "Second"),
        ]

        result = module.ExcelPrintSetSession(rows, sheets).validate()

        self.assertFalse(result.can_continue)
        self.assertEqual(len(result.number_discrepancies), 2)
        self.assertEqual(
            set(row.excel_row for row in result.number_discrepancies),
            set([1, 2])
        )
        self.assertEqual(
            set(row.reason for row in result.number_discrepancies),
            set(["Duplicate imported sheet number."])
        )

    def test_only_unique_missing_rows_with_names_can_be_selected_to_create(self):
        module = _load_module()
        rows = [
            module.ExcelImportRow(1, "A900", "New Sheet"),
            module.ExcelImportRow(2, "A901", ""),
            module.ExcelImportRow(3, "A902", "First Duplicate"),
            module.ExcelImportRow(4, "A902", "Second Duplicate"),
            module.ExcelImportRow(5, "", "No Number"),
            module.ExcelImportRow(6, "A001", "Existing"),
        ]
        session = module.ExcelPrintSetSession(
            rows, [_FakeSheet("A001", "Existing")])

        result = session.validate()
        by_number = {
            row.number: row for row in result.number_discrepancies
        }

        self.assertTrue(by_number["A900"].can_create)
        self.assertFalse(by_number["A900"].is_selected)
        self.assertFalse(by_number["A901"].can_create)
        self.assertFalse(by_number["A902"].can_create)
        self.assertFalse(by_number[""].can_create)

    def test_replacing_model_sheets_turns_created_rows_into_matches(self):
        module = _load_module()
        session = module.ExcelPrintSetSession(
            [module.ExcelImportRow(1, "A900", "New Sheet")], [])
        discrepancy = session.validate().number_discrepancies[0]
        discrepancy.is_selected = True

        session.set_model_sheets([_FakeSheet("A900", "New Sheet")])
        result = session.validate()

        self.assertTrue(result.can_continue)
        self.assertEqual([row.number for row in result.final_rows], ["A900"])

    def test_selected_creations_and_renames_become_staged_excel_rows(self):
        module = _load_module()
        rows = [
            module.ExcelImportRow(1, "A001", "Excel Detail"),
            module.ExcelImportRow(2, "A900", "Excel New Sheet"),
        ]
        session = module.ExcelPrintSetSession(
            rows, [_FakeSheet("A001", "Revit Detail")])
        first = session.validate()

        session.stage_renames(first.name_discrepancies)
        session.stage_creations(first.number_discrepancies, 321)
        result = session.validate()

        self.assertTrue(result.can_continue)
        self.assertEqual([row.number for row in result.final_rows],
                         ["A001", "A900"])
        self.assertTrue(result.final_rows[0].stage_name)
        self.assertFalse(result.final_rows[0].is_pending)
        self.assertTrue(result.final_rows[1].is_pending)
        self.assertEqual(result.final_rows[1].template_sheet_id, 321)

    def test_ignoring_selected_discrepancies_loads_them(self):
        module = _load_module()
        rows = [
            module.ExcelImportRow(1, "A001", "First"),
            module.ExcelImportRow(2, "A999", "Missing"),
            module.ExcelImportRow(3, "A002", "Excel Second"),
            module.ExcelImportRow(4, "A003", "Third"),
        ]
        session = module.ExcelPrintSetSession(
            rows, [
                _FakeSheet("A001", "First"),
                _FakeSheet("A002", "Revit Second"),
                _FakeSheet("A003", "Third"),
            ])

        first = session.validate()
        first.number_discrepancies[0].is_selected = True
        first.name_discrepancies[0].is_selected = True
        session.ignore_number_rows(first.number_discrepancies)
        session.ignore_name_rows(first.name_discrepancies)
        result = session.validate()

        self.assertTrue(result.can_continue)
        self.assertEqual(result.number_discrepancies, [])
        self.assertEqual(result.name_discrepancies, [])
        self.assertEqual([row.number for row in result.final_rows],
                         ["A001", "A002", "A003"])
        self.assertEqual([row.excel_row for row in result.visible_rows],
                         [1, 2, 3, 4])

    def test_revision_filter_hides_unresolved_rows_and_preserves_matching_order(self):
        module = _load_module()
        rows = [
            module.ExcelImportRow(1, "A001", "First"),
            module.ExcelImportRow(2, "A999", "Missing"),
            module.ExcelImportRow(3, "A002", "Second"),
        ]
        sheets = [
            _FakeSheet("A001", "First", revision_ids=[_FakeElementId(10)]),
            _FakeSheet("A002", "Second", revision_ids=[_FakeElementId(20)]),
        ]

        result = module.ExcelPrintSetSession(rows, sheets).validate([20])

        self.assertTrue(result.can_continue)
        self.assertEqual(result.number_discrepancies, [])
        self.assertEqual([row.number for row in result.final_rows], ["A002"])

    def test_xlsx_reader_uses_first_two_visible_columns_and_keeps_first_row(self):
        module = _load_module()
        temp_dir = tempfile.mkdtemp()
        try:
            workbook_path = os.path.join(temp_dir, "Visible Rows.xlsx")
            _write_test_xlsx(workbook_path)

            tables = module.read_workbook_tables(workbook_path)
            source = module.default_source(tables)
            rows = module.build_import_rows(
                module.table_by_name(tables, source.sheet_name), source)

            self.assertEqual((source.sheet_name, source.number_col,
                              source.name_col), ("Visible", 1, 3))
            self.assertEqual(
                [(row.excel_row, row.sheet_number, row.sheet_name)
                 for row in rows],
                [(1, "A001", "First"), (3, "A003", "Third")]
            )
        finally:
            shutil.rmtree(temp_dir)

    def _tables_fixture(self, module):
        hidden = module.ExcelTable("Hidden", False, [(1, {1: "X", 2: "Y"})])
        rows = [
            (1, {1: "Number", 2: "Discipline", 3: "Name"}),
            (2, {1: "E1.0", 2: "E", 3: "Site"}),
            (3, {1: "E2.0", 2: "E", 3: "Power"}),
            (4, {1: "M1.0", 2: "M", 3: "Mech"}),
            (5, {1: "M2.0", 3: "No discipline"}),
            (6, {1: "E9.0", 2: "E", 3: "Hidden row"}),
        ]
        log = module.ExcelTable("Log", True, rows, hidden_rows=[6])
        return [hidden, log]

    def test_default_source_skips_hidden_worksheets(self):
        module = _load_module()
        tables = self._tables_fixture(module)
        source = module.default_source(tables)
        self.assertEqual(
            (source.sheet_name, source.number_col, source.name_col),
            ("Log", 1, 2))

    def test_chosen_columns_and_filter_drive_import_rows(self):
        module = _load_module()
        table = self._tables_fixture(module)[1]
        source = module.ExcelSource("Log", 1, 3, {2: set(["E"])})
        rows = module.build_import_rows(table, source)
        self.assertEqual(
            [(row.excel_row, row.sheet_number, row.sheet_name)
             for row in rows],
            [(2, "E1.0", "Site"), (3, "E2.0", "Power")])
        source.filters = {2: set([module.BLANK_VALUE])}
        self.assertEqual(
            [row.sheet_number for row in module.build_import_rows(
                table, source)], ["M2.0"])

    def test_filter_choices_follow_other_filters_like_excel(self):
        module = _load_module()
        table = self._tables_fixture(module)[1]
        source = module.ExcelSource("Log", 1, 3, {2: set(["M"])})
        own = module.filter_choices(table, source, 2)
        self.assertEqual(
            [(c.value, c.count, c.is_checked) for c in own],
            [("Discipline", 1, False), ("E", 2, False), ("M", 1, True),
             (module.BLANK_VALUE, 1, False)])
        others = module.filter_choices(table, source, 1)
        self.assertEqual([c.value for c in others], ["M1.0"])
        self.assertTrue(all(c.is_checked for c in others))

    def test_column_labels_and_description(self):
        module = _load_module()
        table = module.ExcelTable(
            "Log", True, [(1, {1: "Number", 28: "x" * 50})],
            hidden_cols=[28])
        self.assertEqual(module.column_label(table, 1), "A - Number")
        self.assertEqual(module.column_label(table, 28),
                         "AB - " + "x" * 37 + "... (hidden)")
        source = module.ExcelSource("Log", 1, 28, {28: set(["x"])})
        self.assertEqual(
            module.describe_source(source),
            "Worksheet 'Log'  |  Sheet Number: column A  |  "
            "Sheet Name: column AB  |  Filtered: column(s) AB")

    def test_numbers_read_as_excel_shows_them(self):
        module = _load_module()
        self.assertEqual(module._number_text("101"), "101")
        self.assertEqual(module._number_text("101.0"), "101")
        self.assertEqual(module._number_text("1.1000000000000001"), "1.1")
        self.assertEqual(module._number_text("2.25"), "2.25")
        self.assertEqual(module._number_text("not a number"),
                         "not a number")

    def test_set_rows_drops_choices_keyed_by_old_rows(self):
        module = _load_module()
        rows = [module.ExcelImportRow(1, "A001", "First")]
        session = module.ExcelPrintSetSession(rows, [])
        result = session.validate()
        result.number_discrepancies[0].is_selected = True
        session.ignore_number_rows(result.number_discrepancies)
        session.stage_renames(result.number_discrepancies)
        session.set_rows([module.ExcelImportRow(1, "B001", "Other")])
        self.assertEqual(len(session.validate().number_discrepancies), 1)
        self.assertEqual(session.rows[0].sheet_number, "B001")

    def test_collect_print_set_names_sorts_existing_native_sets(self):
        module = _load_print_sets_module()

        class _FakeFramework(object):
            @staticmethod
            def get_type(value):
                return value

        class _FakeViewSheetSet(object):
            pass

        class _Collector(object):
            def __init__(self, doc):
                self._doc = doc

            def OfClass(self, cls):
                return self

            def WhereElementIsNotElementType(self):
                return self

            def ToElements(self):
                return list(self._doc.elements)

        class _FakeDB(object):
            ViewSheetSet = _FakeViewSheetSet
            FilteredElementCollector = _Collector

        class _Set(object):
            def __init__(self, name):
                self.Name = name

        class _Doc(object):
            elements = [_Set("Z Set"), _Set("A Set"), _Set("")]

        names = module.collect_print_set_names(
            _Doc(),
            _FakeDB,
            _FakeFramework
        )

        self.assertEqual(names, ["A Set", "Z Set"])


if __name__ == "__main__":
    unittest.main()
