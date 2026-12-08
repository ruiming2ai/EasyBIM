# -*- coding: utf-8 -*-
"""Helpers for loading ordered native print sets from visible Excel rows."""

import io
import os
import posixpath
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
import zipfile


SUPPORTED_EXTENSIONS = (".xlsx", ".xlsm")

_MAIN_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_REL_NS = "{http://schemas.openxmlformats.org/package/2006/relationships}"
_OFFICE_REL_NS = (
    "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
)


try:
    _TEXT_TYPES = (basestring,)
except NameError:
    _TEXT_TYPES = (str,)


class UnsupportedExcelFile(Exception):
    """Raised when the import file cannot be read by this command."""


class ExcelImportRow(object):
    """Raw visible row imported from Excel."""

    def __init__(self, excel_row, sheet_number, sheet_name):
        self.excel_row = int(excel_row)
        self.row_id = int(excel_row)
        self.sheet_number = _safe_text(sheet_number)
        self.sheet_name = _safe_text(sheet_name)
        self.number = self.sheet_number
        self.name = self.sheet_name


class DiscrepancyRow(object):
    """Validation row shown in the missing-number/name tables."""

    def __init__(self, import_row, reason, revit_sheet=None,
                 can_create=False):
        self.source_row = import_row
        self.excel_row = getattr(import_row, "excel_row", 0)
        self.number = getattr(import_row, "sheet_number", "")
        self.excel_name = _safe_text(
            getattr(import_row, "sheet_name", ""))
        self.revit_name = _safe_text(
            getattr(revit_sheet, "Name", ""))
        self.name = self.excel_name
        self.reason = reason
        self.revit_sheet = revit_sheet
        self.can_create = bool(can_create)
        self.can_rename = bool(
            revit_sheet is not None and normalize_key(self.excel_name))
        # One checkbox serves the action selected in the row's panel:
        # create/ignore for number discrepancies and rename/ignore for name
        # discrepancies.
        self.is_selected = False


class ExcelPrintSetRow(object):
    """Validated sheet row ready for native print-set saving."""

    def __init__(self, import_row, revit_sheet, index,
                 template_sheet_id=None, stage_name=False):
        self.source_row = import_row
        self.revit_sheet = revit_sheet
        self.excel_row = getattr(import_row, "excel_row", 0)
        self.index = index
        self.template_sheet_id = template_sheet_id
        self.is_pending = template_sheet_id is not None
        self.stage_name = bool(stage_name)
        self.number = _safe_text(getattr(
            revit_sheet, "SheetNumber", import_row.sheet_number))
        self.name = _safe_text(getattr(
            revit_sheet, "Name", import_row.sheet_name))
        self.printable = bool(getattr(revit_sheet, "CanBePrinted", False)) \
            if revit_sheet is not None else False
        self.status = "Printable" if self.printable else "Skipped"


class ExcelValidationResult(object):
    def __init__(self, number_discrepancies, name_discrepancies, final_rows,
                 visible_rows):
        self.number_discrepancies = list(number_discrepancies or [])
        self.name_discrepancies = list(name_discrepancies or [])
        self.final_rows = list(final_rows or [])
        self.visible_rows = list(visible_rows or [])
        self.can_continue = (
            not self.number_discrepancies and not self.name_discrepancies
        )


class ExcelPrintSetSession(object):
    """Mutable import session that validates a model-sheet snapshot."""

    def __init__(self, rows, model_sheets):
        self.rows = list(rows or [])
        self._creation_templates = {}
        self._renamed_row_ids = set()
        self._accepted_number_row_ids = set()
        self._accepted_name_row_ids = set()
        self.set_model_sheets(model_sheets)

    def set_rows(self, rows):
        """Swap in rows read with another worksheet/columns/filter.

        Staged choices are keyed by Excel row number, which now points at
        different data, so they are dropped.
        """
        self.rows = list(rows or [])
        self._creation_templates = {}
        self._renamed_row_ids = set()
        self._accepted_number_row_ids = set()
        self._accepted_name_row_ids = set()

    def set_model_sheets(self, model_sheets):
        """Replace the model snapshot after immediate sheet creation."""
        self.model_sheets = list(model_sheets or [])
        self._sheet_by_number = _build_sheet_index(self.model_sheets)

    def stage_creations(self, discrepancy_rows, template_sheet_id):
        """Mark selected missing rows for creation during Apply Changes."""
        for discrepancy in discrepancy_rows or []:
            source_row = getattr(discrepancy, "source_row", None)
            if source_row is not None:
                self._creation_templates[source_row.row_id] = template_sheet_id

    def stage_renames(self, discrepancy_rows):
        """Mark selected name discrepancies for a staged Excel rename."""
        for discrepancy in discrepancy_rows or []:
            source_row = getattr(discrepancy, "source_row", None)
            if source_row is not None:
                self._renamed_row_ids.add(source_row.row_id)

    def ignore_number_rows(self, discrepancy_rows):
        """Accept selected number discrepancies so they load instead of block."""
        self._accept_selected_rows(
            discrepancy_rows, self._accepted_number_row_ids)

    def ignore_name_rows(self, discrepancy_rows):
        """Accept selected name discrepancies so they load instead of block."""
        self._accept_selected_rows(
            discrepancy_rows, self._accepted_name_row_ids)

    def _accept_selected_rows(self, discrepancy_rows, target_set):
        for discrepancy in discrepancy_rows or []:
            if not getattr(discrepancy, "is_selected", False):
                continue
            source_row = getattr(discrepancy, "source_row", None)
            if source_row is not None:
                target_set.add(source_row.row_id)

    def validate(self, selected_revision_ids=None):
        selected_revision_ids = set([
            int(x) for x in selected_revision_ids or []
        ])
        visible_rows = []
        for import_row in self.rows:
            if not _row_matches_revision_filter(
                    import_row,
                    self._sheet_by_number,
                    selected_revision_ids
            ):
                continue
            visible_rows.append(import_row)

        number_counts = {}
        for import_row in visible_rows:
            number_key = normalize_key(import_row.sheet_number)
            if not number_key:
                continue
            number_counts[number_key] = number_counts.get(number_key, 0) + 1

        number_discrepancies = []
        name_discrepancies = []
        matched_pairs = []

        for import_row in visible_rows:
            row_id = import_row.row_id
            number_key = normalize_key(import_row.sheet_number)
            if not number_key:
                if row_id in self._accepted_number_row_ids:
                    continue
                number_discrepancies.append(
                    DiscrepancyRow(import_row, "Sheet number is blank.")
                )
                continue
            if number_counts.get(number_key, 0) > 1:
                if row_id not in self._accepted_number_row_ids:
                    number_discrepancies.append(
                        DiscrepancyRow(
                            import_row,
                            "Duplicate imported sheet number."
                        )
                    )
                    continue

            revit_sheet = self._sheet_by_number.get(number_key)
            if revit_sheet is None:
                template_sheet_id = self._creation_templates.get(row_id)
                if template_sheet_id is not None:
                    matched_pairs.append((import_row, None,
                                          template_sheet_id, False))
                    continue
                if row_id in self._accepted_number_row_ids:
                    continue
                number_discrepancies.append(
                    DiscrepancyRow(
                        import_row,
                        "Sheet number was not found in the model.",
                        can_create=bool(normalize_key(import_row.sheet_name))
                    )
                )
                continue

            name_key = normalize_key(import_row.sheet_name)
            model_name_key = normalize_key(getattr(revit_sheet, "Name", ""))
            if name_key != model_name_key:
                if import_row.row_id in self._renamed_row_ids:
                    matched_pairs.append((import_row, revit_sheet,
                                          None, True))
                    continue
                if row_id in self._accepted_name_row_ids:
                    matched_pairs.append((import_row, revit_sheet,
                                          None, False))
                    continue
                name_discrepancies.append(
                    DiscrepancyRow(
                        import_row,
                        "Sheet name does not match the model sheet name.",
                        revit_sheet=revit_sheet
                    )
                )
                continue

            matched_pairs.append((import_row, revit_sheet, None, False))

        final_rows = [
            ExcelPrintSetRow(import_row, revit_sheet, index + 1,
                             template_sheet_id, stage_name)
            for index, (import_row, revit_sheet, template_sheet_id,
                        stage_name) in enumerate(matched_pairs)
        ]
        return ExcelValidationResult(
            number_discrepancies,
            name_discrepancies,
            final_rows,
            visible_rows
        )


def _safe_text(value):
    if value is None:
        return ""
    if isinstance(value, _TEXT_TYPES):
        return value
    try:
        return str(value)
    except Exception:
        try:
            return unicode(value)
        except Exception:
            return ""


def default_print_set_name_from_path(excel_path):
    return os.path.splitext(os.path.basename(_safe_text(excel_path)))[0]


def normalize_key(value):
    text = _safe_text(value)
    try:
        text = unicodedata.normalize("NFKC", text)
    except Exception:
        pass

    chars = []
    for char in text:
        category = unicodedata.category(char)
        if category == "Cf":
            continue
        if char in (
                u"\u2010", u"\u2011", u"\u2012", u"\u2013",
                u"\u2014", u"\u2015", u"\u2212", u"\ufe58",
                u"\ufe63", u"\uff0d"):
            chars.append("-")
            continue
        if category.startswith("Z") or char in ("\t", "\r", "\n", "\v", "\f"):
            chars.append(" ")
            continue
        chars.append(char)

    collapsed = re.sub(r"\s+", " ", "".join(chars)).strip()
    try:
        return collapsed.casefold()
    except AttributeError:
        return collapsed.lower()


BLANK_VALUE = u"(Blanks)"


class ExcelTable(object):
    """One worksheet: every row (hidden too) as {column_index: text}."""

    def __init__(self, name, visible, rows, hidden_rows=None,
                 hidden_cols=None):
        self.name = _safe_text(name)
        self.visible = bool(visible)
        self.rows = list(rows or [])
        self.hidden_rows = set(hidden_rows or [])
        self.hidden_cols = set(hidden_cols or [])

    def column_indexes(self):
        used = set()
        for _, cells in self.rows:
            for index, text in cells.items():
                if _safe_text(text).strip():
                    used.add(index)
        return sorted(used)

    def visible_rows(self):
        return [(excel_row, cells) for excel_row, cells in self.rows
                if excel_row not in self.hidden_rows]


class ExcelSource(object):
    """Which worksheet and columns to load, plus Excel-style filters.

    ``filters`` maps a column index to the set of allowed cell values
    (cell text stripped; blank cells are BLANK_VALUE).
    """

    def __init__(self, sheet_name, number_col, name_col, filters=None):
        self.sheet_name = _safe_text(sheet_name)
        self.number_col = number_col
        self.name_col = name_col
        self.filters = dict(filters or {})

    def copy(self):
        return ExcelSource(
            self.sheet_name, self.number_col, self.name_col,
            dict((col, set(values))
                 for col, values in self.filters.items()))


def column_letter(index):
    letters = u""
    index = int(index)
    while index > 0:
        index, remainder = divmod(index - 1, 26)
        letters = chr(ord("A") + remainder) + letters
    return letters


def column_label(table, index):
    """``"C - Sheet Name"`` from the first non-blank visible cell."""
    first = u""
    for _, cells in table.visible_rows():
        text = _safe_text(cells.get(index, u"")).strip()
        if text:
            first = text
            break
    if len(first) > 40:
        first = first[:37] + u"..."
    label = column_letter(index)
    if first:
        label = u"{0} - {1}".format(label, first)
    if index in table.hidden_cols:
        label += u" (hidden)"
    return label


def table_by_name(tables, name):
    for table in tables or []:
        if table.name == name:
            return table
    return None


def default_columns(table):
    """The first two visible used columns (the original contract)."""
    columns = [index for index in table.column_indexes()
               if index not in table.hidden_cols]
    if len(columns) < 2:
        columns = table.column_indexes()
    if len(columns) < 2:
        return None, None
    return columns[0], columns[1]


def default_source(tables):
    """First visible worksheet with two usable columns."""
    for table in tables or []:
        if not table.visible:
            continue
        number_col, name_col = default_columns(table)
        if number_col is not None:
            return ExcelSource(table.name, number_col, name_col)
    raise UnsupportedExcelFile(
        "No visible worksheet has two columns to read sheet numbers and "
        "names from.")


def filter_value(text):
    text = _safe_text(text).strip()
    return text if text else BLANK_VALUE


def _source_rows(table, source, skip_col=None):
    """Visible rows passing every filter except ``skip_col``'s."""
    rows = []
    for excel_row, cells in table.visible_rows():
        keep = True
        for col, allowed in source.filters.items():
            if col == skip_col:
                continue
            if filter_value(cells.get(col, u"")) not in allowed:
                keep = False
                break
        if keep:
            rows.append((excel_row, cells))
    return rows


def build_import_rows(table, source):
    """ExcelImportRows for the chosen columns of the filtered visible rows.

    Rows hidden in Excel stay skipped; no header row is skipped.
    """
    rows = []
    for excel_row, cells in _source_rows(table, source):
        sheet_number = _safe_text(cells.get(source.number_col, u""))
        sheet_name = _safe_text(cells.get(source.name_col, u""))
        if not normalize_key(sheet_number) and not normalize_key(sheet_name):
            continue
        rows.append(ExcelImportRow(excel_row, sheet_number, sheet_name))
    return rows


def _natural_key(text):
    parts = re.split(r"(\d+)", _safe_text(text).lower())
    return [(0, int(part), u"") if part.isdigit() else (1, 0, part)
            for part in parts]


class FilterChoice(object):
    """One value row in the filter list (WPF binds is_checked/label)."""

    def __init__(self, value, count, is_checked):
        self.value = value
        self.count = count
        self.is_checked = bool(is_checked)
        self.label = u"{0}  ({1})".format(value, count)


def filter_choices(table, source, col):
    """Excel-like value list for ``col``: values of rows passing the
    other columns' filters, checked unless excluded by this column's."""
    counts = {}
    for _, cells in _source_rows(table, source, skip_col=col):
        value = filter_value(cells.get(col, u""))
        counts[value] = counts.get(value, 0) + 1
    allowed = source.filters.get(col)
    values = sorted((v for v in counts if v != BLANK_VALUE),
                    key=_natural_key)
    if BLANK_VALUE in counts:
        values.append(BLANK_VALUE)
    return [FilterChoice(value, counts[value],
                         allowed is None or value in allowed)
            for value in values]


def describe_source(source):
    text = u"Worksheet '{0}'  |  Sheet Number: column {1}  |  " \
           u"Sheet Name: column {2}".format(
               source.sheet_name, column_letter(source.number_col),
               column_letter(source.name_col))
    if source.filters:
        text += u"  |  Filtered: column(s) {0}".format(u", ".join(
            column_letter(col) for col in sorted(source.filters)))
    return text


def read_workbook_tables(excel_path):
    """Every worksheet of an .xlsx/.xlsm as an ExcelTable, in tab order."""
    excel_path = _safe_text(excel_path)
    extension = os.path.splitext(excel_path)[1].lower()
    if extension not in SUPPORTED_EXTENSIONS:
        raise UnsupportedExcelFile(
            "Only .xlsx and .xlsm files are supported.")
    try:
        workbook = zipfile.ZipFile(
            _memory_file(_read_file_bytes(excel_path)))
    except Exception as open_err:
        raise UnsupportedExcelFile(str(open_err))
    try:
        shared_strings = _read_shared_strings(workbook)
        tables = []
        for name, visible, part_path in _sheet_parts(workbook):
            tables.append(_read_table(
                workbook, name, visible, part_path, shared_strings))
    finally:
        workbook.close()
    if not tables:
        raise UnsupportedExcelFile("No worksheets were found.")
    return tables


def _sheet_parts(workbook):
    workbook_root = _read_xml(workbook, "xl/workbook.xml")
    rel_root = _read_xml(workbook, "xl/_rels/workbook.xml.rels")
    relationships = {}
    for rel in rel_root.findall(_REL_NS + "Relationship"):
        rel_id = rel.attrib.get("Id")
        if rel_id:
            relationships[rel_id] = rel.attrib.get("Target", "")
    sheets_root = workbook_root.find(_MAIN_NS + "sheets")
    parts = []
    if sheets_root is None:
        return parts
    for sheet in sheets_root.findall(_MAIN_NS + "sheet"):
        target = relationships.get(sheet.attrib.get(_OFFICE_REL_NS + "id"))
        if not target:
            continue
        if target.startswith("/"):
            part_path = target.lstrip("/")
        else:
            part_path = posixpath.normpath(posixpath.join("xl", target))
        state = sheet.attrib.get("state", "visible").lower()
        parts.append((sheet.attrib.get("name", ""),
                      state not in ("hidden", "veryhidden"), part_path))
    return parts


def _read_table(workbook, name, visible, part_path, shared_strings):
    sheet_root = _read_xml(workbook, part_path)
    hidden_cols = _hidden_column_indexes(sheet_root)
    hidden_rows = set()
    rows = []
    sheet_data = sheet_root.find(_MAIN_NS + "sheetData")
    if sheet_data is not None:
        for row_node in sheet_data.findall(_MAIN_NS + "row"):
            excel_row = _safe_int(row_node.attrib.get("r"), len(rows) + 1)
            if row_node.attrib.get("hidden") in ("1", "true"):
                hidden_rows.add(excel_row)
            cells = {}
            for cell in row_node.findall(_MAIN_NS + "c"):
                col_index = _column_index_from_ref(cell.attrib.get("r", ""))
                if col_index is None:
                    continue
                cells[col_index] = _cell_text(cell, shared_strings)
            rows.append((excel_row, cells))
    return ExcelTable(name, visible, rows, hidden_rows, hidden_cols)


def _read_file_bytes(excel_path):
    try:
        from easybim.excel_workbook import read_file_bytes
    except Exception:
        # Loaded standalone by a desktop test, without the package.
        with open(excel_path, "rb") as handle:
            return handle.read()
    return read_file_bytes(excel_path)


def _memory_file(data):
    # IronPython 2.7's io.BytesIO reads back bytes, which its zipfile
    # rejects ("expected str, got bytes"); StringIO reads back str.
    if sys.version_info[0] < 3:
        from StringIO import StringIO
        return StringIO(data)
    return io.BytesIO(data)


def _parse_xml(data):
    # IronPython's XML parser rejects bytes ("expected str, got bytes").
    if not isinstance(data, str):
        data = data.decode("utf-8-sig")
    elif data.startswith(u"﻿"):
        data = data[1:]
    return ET.fromstring(data)


def _read_xml(workbook, name):
    try:
        return _parse_xml(workbook.read(name))
    except KeyError:
        raise UnsupportedExcelFile("Missing workbook part: {}".format(name))


def _read_shared_strings(workbook):
    try:
        root = _parse_xml(workbook.read("xl/sharedStrings.xml"))
    except KeyError:
        return []

    strings = []
    for item in root.findall(_MAIN_NS + "si"):
        pieces = []
        for text_node in item.iter(_MAIN_NS + "t"):
            pieces.append(text_node.text or "")
        strings.append("".join(pieces))
    return strings


def _hidden_column_indexes(sheet_root):
    hidden_cols = set()
    cols_root = sheet_root.find(_MAIN_NS + "cols")
    if cols_root is None:
        return hidden_cols
    for col in cols_root.findall(_MAIN_NS + "col"):
        if col.attrib.get("hidden") not in ("1", "true"):
            continue
        min_col = _safe_int(col.attrib.get("min"), 0)
        max_col = _safe_int(col.attrib.get("max"), min_col)
        for col_index in range(min_col, max_col + 1):
            hidden_cols.add(col_index)
    return hidden_cols


def _cell_text(cell, shared_strings):
    cell_type = cell.attrib.get("t", "")
    if cell_type == "inlineStr":
        pieces = []
        for text_node in cell.iter(_MAIN_NS + "t"):
            pieces.append(text_node.text or "")
        return "".join(pieces)

    value_node = cell.find(_MAIN_NS + "v")
    value = "" if value_node is None else _safe_text(value_node.text)
    if cell_type == "s":
        index = _safe_int(value, -1)
        if 0 <= index < len(shared_strings):
            return shared_strings[index]
        return ""
    if cell_type == "b":
        return "TRUE" if value == "1" else "FALSE"
    if cell_type in ("", "n"):
        return _number_text(value)
    return value


def _number_text(value):
    """Numbers as Excel shows them by default: 101 not 101.0, and no
    binary noise such as 1.1000000000000001."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return value
    if number != number or number in (float("inf"), float("-inf")):
        return value
    if number == int(number) and abs(number) < 1e15:
        return u"{0}".format(int(number))
    # repr, not str: Python 2's str() keeps only 12 significant digits.
    return u"{0}".format(repr(float("%.15g" % number)))


def _column_index_from_ref(cell_ref):
    match = re.match(r"([A-Za-z]+)", _safe_text(cell_ref))
    if not match:
        return None
    index = 0
    for char in match.group(1).upper():
        index = (index * 26) + ord(char) - ord("A") + 1
    return index


def _safe_int(value, fallback=0):
    try:
        return int(value)
    except Exception:
        return fallback


def _build_sheet_index(sheets):
    sheet_by_number = {}
    for sheet in sheets or []:
        number_key = normalize_key(getattr(sheet, "SheetNumber", ""))
        if number_key and number_key not in sheet_by_number:
            sheet_by_number[number_key] = sheet
    return sheet_by_number


def _row_matches_revision_filter(import_row, sheet_by_number,
                                 selected_revision_ids):
    if not selected_revision_ids:
        return True
    sheet = sheet_by_number.get(normalize_key(import_row.sheet_number))
    if sheet is None:
        return False
    return _sheet_has_revision(sheet, selected_revision_ids)


def _sheet_has_revision(sheet, selected_revision_ids):
    if not selected_revision_ids:
        return True
    try:
        for rev_id in sheet.GetAllRevisionIds():
            rev_int = _get_element_id_value(rev_id)
            if rev_int is not None and int(rev_int) in selected_revision_ids:
                return True
    except Exception:
        return False
    return False


def _get_element_id_value(element_id):
    if element_id is None:
        return None
    for attr in ("IntegerValue", "Value"):
        try:
            value = getattr(element_id, attr)
            if value is not None:
                return int(value)
        except Exception:
            continue
    try:
        return int(element_id)
    except Exception:
        return None
