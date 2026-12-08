# -*- coding: utf-8 -*-
"""Dialog windows for Sheet Manager (one class per bundle XAML)."""

from __future__ import print_function

import clr

clr.AddReference("PresentationFramework")
clr.AddReference("PresentationCore")
clr.AddReference("WindowsBase")

from System.Windows import Thickness
from System.Windows import RoutedEventHandler
from System.Windows.Controls.Primitives import ButtonBase
from System.Windows.Controls import ComboBox
from System.Windows.Controls import ComboBoxItem
from System.Windows.Controls import Orientation
from System.Windows.Controls import StackPanel
from System.Collections import ArrayList
from System.Windows.Data import ListCollectionView, PropertyGroupDescription

from pyrevit import forms

from easybim import excel_print_sets

import sheet_manager_state as state


def _combo_key(combo):
    item = combo.SelectedItem
    if item is None:
        return None
    return getattr(item, "Tag", None)


def _add_combo_item(combo, label, key):
    item = ComboBoxItem()
    item.Content = label
    item.Tag = key
    combo.Items.Add(item)
    return item


def _select_combo_key(combo, key):
    for pos in range(combo.Items.Count):
        item = combo.Items[pos]
        if getattr(item, "Tag", None) == key:
            combo.SelectedIndex = pos
            return
    if combo.Items.Count:
        combo.SelectedIndex = 0


class ApplyResultsWindow(forms.WPFWindow):
    """Apply Changes summary: counts + tabbed change/error grids."""

    def __init__(self, xaml_file_name, results):
        self._is_ready = False
        forms.WPFWindow.__init__(self, xaml_file_name)

        self.modified_tb.Text = \
            "Modified Sheets: {0}".format(results.modified_count())
        self.created_tb.Text = \
            "Created Sheets: {0}".format(results.created_count)
        self.params_tb.Text = \
            "Updated Parameters: {0}".format(
                results.updated_parameter_count)
        self.revadded_tb.Text = \
            "Revisions Added: {0}".format(results.revisions_added)
        self.revremoved_tb.Text = \
            "Revisions Removed: {0}".format(results.revisions_removed)

        self.params_tab.Header = "Parameter Changes ({0})".format(
            len(results.parameter_changes))
        self.revisions_tab.Header = "Revision Changes ({0})".format(
            len(results.revision_changes))
        self.sheets_tab.Header = "Sheet Changes ({0})".format(
            len(results.sheet_changes))
        self.errors_tab.Header = "Errors/Warnings ({0})".format(
            len(results.errors))

        self.params_dg.ItemsSource = list(results.parameter_changes)
        self.revisions_dg.ItemsSource = list(results.revision_changes)
        self.sheets_dg.ItemsSource = list(results.sheet_changes)
        self.errors_dg.ItemsSource = list(results.errors)
        self._is_ready = True

    def ok_clicked(self, sender, args):
        del sender, args
        self.Close()


def show_apply_results(results):
    ApplyResultsWindow("ApplyResultsDialog.xaml", results).ShowDialog()


class _LinkResultRow(object):
    __slots__ = ("name", "element_type", "status", "error")

    def __init__(self, name, element_type, status, error):
        self.name = name
        self.element_type = element_type
        self.status = status
        self.error = error


class ReloadLinksResultsWindow(forms.WPFWindow):
    """Reload Links results: per-item status table."""

    def __init__(self, xaml_file_name, items):
        self._is_ready = False
        forms.WPFWindow.__init__(self, xaml_file_name)

        rows = [_LinkResultRow(
            i.get("name", ""), i.get("element_type", ""),
            i.get("status", ""), i.get("error", ""))
            for i in (items or [])]

        reloaded = sum(1 for r in rows if r.status == "Reloaded")
        errors = sum(1 for r in rows if r.status == "Error")
        skipped = len(rows) - reloaded - errors
        parts = ["Reloaded: {0}".format(reloaded)]
        if errors:
            parts.append("Errors: {0}".format(errors))
        if skipped:
            parts.append("Skipped: {0}".format(skipped))
        self.summary_tb.Text = "  |  ".join(parts)

        self.results_dg.ItemsSource = rows
        self._is_ready = True

    def ok_clicked(self, sender, args):
        del sender, args
        self.Close()


class LoadFromSourceWindow(forms.WPFWindow):
    """Shared picker for Load Sheet List / Load Print Set."""

    def __init__(self, xaml_file_name, mode, names):
        self._is_ready = False
        self.result = None
        self._mode = mode
        forms.WPFWindow.__init__(self, xaml_file_name)
        if mode == "schedule":
            self.Title = "Load Sheet List"
            self.prompt_tb.Text = "Sheet List:"
            self.show_element(self.numbersonly_cb)
        else:
            self.Title = "Load Print Set"
            self.prompt_tb.Text = "Print Set:"
            self.show_element(self.numbersonly_cb)
        for name in names:
            self.source_cb.Items.Add(name)
        if names:
            self.source_cb.SelectedIndex = 0
        self._is_ready = True

    def ok_clicked(self, sender, args):
        del sender, args
        if self.source_cb.SelectedItem is None:
            return
        self.result = (
            u"{0}".format(self.source_cb.SelectedItem),
            bool(self.numbersonly_cb.IsChecked),
        )
        self.Close()

    def cancel_clicked(self, sender, args):
        del sender, args
        self.Close()


class LoadCustomizedExcelWindow(forms.WPFWindow):
    """Resolve Excel discrepancies before loading its matching sheet rows."""

    def __init__(self, xaml_file_name, excel_path, session, tables, source,
                 template_options=None, comparison_sources=None,
                 comparison_reader=None):
        self._is_ready = False
        self.result = None
        self._session = session
        self._tables = list(tables or [])
        self._source = source
        self._validation = None
        self._template_options = list(template_options or [])
        self._comparison_reader = comparison_reader
        self._comparison_view = None
        forms.WPFWindow.__init__(self, xaml_file_name)
        self.file_tb.Text = excel_path
        self._show_source()
        for kind, source_id, label in comparison_sources or []:
            _add_combo_item(self.comparison_source_cb, label, (kind, source_id))
        self.compare_b.IsEnabled = bool(comparison_sources and comparison_reader)
        if comparison_sources:
            self.comparison_source_cb.SelectedIndex = 0
        else:
            self.comparison_summary_tb.Text = "No Sheet Lists or saved Print Sets are available to compare."
        self._is_ready = True
        self._refresh_validation()

    # ------------------------------------------- worksheet/columns/filter

    def _table(self):
        return excel_print_sets.table_by_name(
            self._tables, self._source.sheet_name)

    def _show_source(self):
        self.source_tb.Text = excel_print_sets.describe_source(self._source)
        self.clearfilters_b.IsEnabled = bool(self._source.filters)

    def _apply_source(self, source):
        """Re-read rows for a new worksheet/columns/filter. Staged
        creations, renames and ignores are dropped with the old rows."""
        self._source = source
        self._session.set_rows(excel_print_sets.build_import_rows(
            self._table(), source))
        self._comparison_view = None
        self.comparison_dg.ItemsSource = None
        self.comparison_summary_tb.Text = \
            "Rows changed. Click Compare to compare again."
        self.comparison_warning_tb.Text = u""
        self._show_source()
        self._refresh_validation()

    def source_clicked(self, sender, args):
        del sender, args
        dialog = ExcelSourceWindow(
            "ExcelSourceDialog.xaml", self._tables, self._source)
        dialog.Owner = self
        dialog.ShowDialog()
        if dialog.result is not None:
            self._apply_source(dialog.result)

    def filter_clicked(self, sender, args):
        del sender, args
        dialog = ExcelFilterWindow(
            "ExcelFilterDialog.xaml", self._table(), self._source)
        dialog.Owner = self
        dialog.ShowDialog()
        if dialog.result is not None:
            self._apply_source(dialog.result)

    def clear_filters_clicked(self, sender, args):
        del sender, args
        source = self._source.copy()
        source.filters = {}
        self._apply_source(source)

    def comparison_source_changed(self, sender, args):
        del sender, args
        if not self._is_ready:
            return
        self._comparison_view = None
        self.comparison_dg.ItemsSource = None
        self.comparison_summary_tb.Text = "Source changed. Click Compare to read this source."
        self.comparison_warning_tb.Text = u""

    def compare_clicked(self, sender, args):
        del sender, args
        source_key = _combo_key(self.comparison_source_cb)
        if source_key is None or self._comparison_reader is None:
            return
        self.comparison_tab.IsSelected = True
        self.comparison_dg.ItemsSource = None
        self._comparison_view = None
        self.comparison_warning_tb.Text = u""
        try:
            result = self._comparison_reader(source_key)
            items = ArrayList()
            for finding in result.findings:
                items.Add(finding)
            view = ListCollectionView(items)
            view.GroupDescriptions.Add(PropertyGroupDescription("group_label"))
            self._comparison_view = view
            self.comparison_dg.ItemsSource = view
            label = self.comparison_source_cb.SelectedItem.Content
            self.comparison_summary_tb.Text = (
                u"{0} — {1} Excel row(s), {2} Revit sheet(s), "
                u"{3} unique selected-source number match(es), {4} finding(s)."
            ).format(label, result.excel_count, result.source_count,
                     result.matched_count, len(result.findings))
            self.comparison_warning_tb.Text = u"\n".join(result.warnings)
        except Exception as error:
            self.comparison_summary_tb.Text = "Comparison failed. No import changes were made."
            forms.alert(str(error), title="Compare Drawing Lists")

    def _refresh_validation(self):
        self._validation = self._session.validate()
        self.number_discrepancies_dg.ItemsSource = \
            self._validation.number_discrepancies
        self.name_discrepancies_dg.ItemsSource = \
            self._validation.name_discrepancies
        self.create_selected_b.IsEnabled = bool(
            self._template_options and any(
                row.can_create
                for row in self._validation.number_discrepancies))
        self.rename_selected_b.IsEnabled = bool(
            any(row.can_rename
                for row in self._validation.name_discrepancies))

        self.summary_tb.Text = (
            u"{0} visible Excel row(s), {1} matching sheet row(s) ready to load."
        ).format(len(self._validation.visible_rows),
                 len(self._validation.final_rows))
        can_load = bool(self._validation.can_continue
                        and self._validation.final_rows)
        self.load_b.IsEnabled = can_load
        if can_load:
            self.hide_element(self.errormsg_block)
            self.errormsg_tb.Text = u""
        elif self._validation.number_discrepancies \
                or self._validation.name_discrepancies:
            self.errormsg_tb.Text = \
                u"Select discrepancies to create, rename, or ignore and load; change the worksheet, columns or filter; or correct Excel or Revit and reload this dialog."
            self.show_element(self.errormsg_block)
        else:
            self.errormsg_tb.Text = \
                u"No matching sheets are available to load."
            self.show_element(self.errormsg_block)

    def create_selected_sheets(self, sender, args):
        del sender, args
        selected = [
            row for row in self._validation.number_discrepancies
            if row.can_create and row.is_selected
        ]
        if not selected:
            forms.alert("Check at least one missing sheet to create.",
                        title="Create Selected Sheets")
            return
        if not self._template_options:
            forms.alert("No usable sheet templates are available.",
                        title="Create Selected Sheets")
            return
        dialog = CreateSheetsFromTemplateWindow(
            "CreateSheetsFromTemplateDialog.xaml", self._template_options,
            len(selected))
        dialog.ShowDialog()
        if dialog.result is None:
            return
        self._session.stage_creations(selected, dialog.result)
        self._refresh_validation()
        forms.alert(
            "Selected sheets are staged for creation. Click Load, then "
            "Apply Changes to create them in Revit.",
            title="Create Selected Sheets")

    def rename_selected_sheets(self, sender, args):
        del sender, args
        selected = [
            row for row in self._validation.name_discrepancies
            if row.can_rename and row.is_selected
        ]
        if not selected:
            forms.alert("Check at least one sheet name to rename.",
                        title="Rename to Match Excel")
            return
        self._session.stage_renames(selected)
        self._refresh_validation()
        forms.alert(
            "Selected sheet names are staged. Click Load, then Apply "
            "Changes to rename them in Revit.",
            title="Rename to Match Excel")

    def skip_selected_numbers(self, sender, args):
        del sender, args
        selected = [
            row for row in self._validation.number_discrepancies
            if row.is_selected
        ]
        if not selected:
            forms.alert(
                "Check at least one sheet-number discrepancy to ignore.",
                title="Ignore and Load")
            return
        self._session.ignore_number_rows(selected)
        self._refresh_validation()

    def skip_selected_names(self, sender, args):
        del sender, args
        selected = [
            row for row in self._validation.name_discrepancies
            if row.is_selected
        ]
        if not selected:
            forms.alert(
                "Check at least one sheet-name discrepancy to ignore.",
                title="Ignore and Load")
            return
        self._session.ignore_name_rows(selected)
        self._refresh_validation()

    def select_all_numbers_clicked(self, sender, args):
        del sender, args
        for row in self._validation.number_discrepancies:
            row.is_selected = True
        self.number_discrepancies_dg.Items.Refresh()

    def none_numbers_clicked(self, sender, args):
        del sender, args
        for row in self._validation.number_discrepancies:
            row.is_selected = False
        self.number_discrepancies_dg.Items.Refresh()

    def select_all_names_clicked(self, sender, args):
        del sender, args
        for row in self._validation.name_discrepancies:
            row.is_selected = True
        self.name_discrepancies_dg.Items.Refresh()

    def none_names_clicked(self, sender, args):
        del sender, args
        for row in self._validation.name_discrepancies:
            row.is_selected = False
        self.name_discrepancies_dg.Items.Refresh()

    def load_clicked(self, sender, args):
        del sender, args
        self._refresh_validation()
        if not self.load_b.IsEnabled:
            return
        self.result = list(self._validation.final_rows)
        self.Close()

    def cancel_clicked(self, sender, args):
        del sender, args
        self.Close()


class ExcelSourceWindow(forms.WPFWindow):
    """Pick the worksheet and the sheet-number / sheet-name columns."""

    PREVIEW_ROWS = 15

    def __init__(self, xaml_file_name, tables, source):
        self._is_ready = False
        self.result = None
        self._tables = list(tables or [])
        self._source = source
        forms.WPFWindow.__init__(self, xaml_file_name)
        for table in self._tables:
            label = table.name if table.visible \
                else u"{0} (hidden)".format(table.name)
            _add_combo_item(self.sheet_cb, label, table.name)
        _select_combo_key(self.sheet_cb, source.sheet_name)
        self._fill_columns(source.number_col, source.name_col)
        self._is_ready = True
        self._refresh_preview()

    def _table(self):
        return excel_print_sets.table_by_name(
            self._tables, _combo_key(self.sheet_cb))

    def _fill_columns(self, number_col, name_col):
        table = self._table()
        self.number_cb.Items.Clear()
        self.name_cb.Items.Clear()
        if table is None:
            return
        for index in table.column_indexes():
            label = excel_print_sets.column_label(table, index)
            _add_combo_item(self.number_cb, label, index)
            _add_combo_item(self.name_cb, label, index)
        _select_combo_key(self.number_cb, number_col)
        _select_combo_key(self.name_cb, name_col)

    def _chosen(self):
        number_col = _combo_key(self.number_cb)
        name_col = _combo_key(self.name_cb)
        if self._table() is None or number_col is None or name_col is None:
            return None
        filters = {}
        if _combo_key(self.sheet_cb) == self._source.sheet_name:
            filters = self._source.copy().filters
        return excel_print_sets.ExcelSource(
            _combo_key(self.sheet_cb), number_col, name_col, filters)

    def _refresh_preview(self):
        source = self._chosen()
        if source is None:
            self.preview_dg.ItemsSource = None
            self.preview_tb.Text = \
                "This worksheet has no columns with values."
            return
        rows = excel_print_sets.build_import_rows(self._table(), source)
        self.preview_dg.ItemsSource = rows[:self.PREVIEW_ROWS]
        self.preview_tb.Text = (
            u"{0} row(s) will be read. Rows hidden in Excel are skipped; "
            u"the first row is not treated as a header.").format(len(rows))

    def sheet_changed(self, sender, args):
        del sender, args
        if not self._is_ready:
            return
        self._is_ready = False
        number_col, name_col = excel_print_sets.default_columns(
            self._table())
        self._fill_columns(number_col, name_col)
        self._is_ready = True
        self._refresh_preview()

    def column_changed(self, sender, args):
        del sender, args
        if self._is_ready:
            self._refresh_preview()

    def ok_clicked(self, sender, args):
        del sender, args
        source = self._chosen()
        if source is None:
            forms.alert("Choose a worksheet and both columns.",
                        title="Worksheet & Columns")
            return
        if source.number_col == source.name_col:
            forms.alert("Sheet Number and Sheet Name must be different "
                        "columns.", title="Worksheet & Columns")
            return
        self.result = source
        self.Close()

    def cancel_clicked(self, sender, args):
        del sender, args
        self.Close()


class ExcelFilterWindow(forms.WPFWindow):
    """Excel-style value filter, one column at a time; filters on
    several columns combine (AND), and each list only offers the values
    left by the other columns' filters."""

    def __init__(self, xaml_file_name, table, source):
        self._is_ready = False
        self.result = None
        self._table = table
        self._working = source.copy()
        self._column = None
        self._choices = []
        forms.WPFWindow.__init__(self, xaml_file_name)
        # Checkboxes live in an item template: catch their clicks here.
        self.values_lb.AddHandler(
            ButtonBase.ClickEvent, RoutedEventHandler(self._value_clicked))
        for index in table.column_indexes():
            label = excel_print_sets.column_label(table, index)
            if index in self._working.filters:
                label += u"  [filtered]"
            _add_combo_item(self.column_cb, label, index)
        start = source.number_col
        if source.filters:
            start = sorted(source.filters)[0]
        _select_combo_key(self.column_cb, start)
        self._is_ready = True
        self._load_column(_combo_key(self.column_cb))

    def _commit_column(self):
        """Store the checkboxes of the column on screen as its filter."""
        if self._column is None:
            return
        checked = set(choice.value for choice in self._choices
                      if choice.is_checked)
        if len(checked) == len(self._choices):
            self._working.filters.pop(self._column, None)
        else:
            self._working.filters[self._column] = checked

    def _load_column(self, column):
        self._column = column
        self._choices = [] if column is None else \
            excel_print_sets.filter_choices(
                self._table, self._working, column)
        self.search_tb.Text = u""
        self._show_choices()

    def _shown_choices(self):
        text = (self.search_tb.Text or u"").strip().lower()
        if not text:
            return list(self._choices)
        return [choice for choice in self._choices
                if text in choice.value.lower()]

    def _show_choices(self):
        self.values_lb.ItemsSource = self._shown_choices()
        self._update_count()

    def column_changed(self, sender, args):
        del sender, args
        if not self._is_ready:
            return
        self._commit_column()
        self._load_column(_combo_key(self.column_cb))

    def search_changed(self, sender, args):
        del sender, args
        if self._is_ready:
            self._show_choices()

    def _update_count(self):
        checked = len([c for c in self._choices if c.is_checked])
        self.count_tb.Text = u"{0} of {1} value(s) selected".format(
            checked, len(self._choices))

    def _value_clicked(self, sender, args):
        del sender, args
        self._update_count()

    def _set_shown(self, checked):
        for choice in self._shown_choices():
            choice.is_checked = checked
        self.values_lb.Items.Refresh()
        self._update_count()

    def select_all_clicked(self, sender, args):
        del sender, args
        self._set_shown(True)

    def none_clicked(self, sender, args):
        del sender, args
        self._set_shown(False)

    def clear_column_clicked(self, sender, args):
        del sender, args
        for choice in self._choices:
            choice.is_checked = True
        self.values_lb.Items.Refresh()
        self._update_count()

    def ok_clicked(self, sender, args):
        del sender, args
        if self._choices and not any(c.is_checked for c in self._choices):
            forms.alert("Check at least one value, or click Cancel.",
                        title="Filter")
            return
        self._commit_column()
        self.result = self._working
        self.Close()

    def cancel_clicked(self, sender, args):
        del sender, args
        self.Close()


class CreateSheetsFromTemplateWindow(forms.WPFWindow):
    """Pick the existing sheet used to create empty Excel sheets."""

    def __init__(self, xaml_file_name, template_options, target_count):
        self._is_ready = False
        self.result = None
        forms.WPFWindow.__init__(self, xaml_file_name)
        self.targets_tb.Text = (
            "Create {0} selected sheet(s) from this template."
        ).format(target_count)
        for sheet_id, label in template_options:
            _add_combo_item(self.source_cb, label, sheet_id)
        if self.source_cb.Items.Count:
            self.source_cb.SelectedIndex = 0
        self._is_ready = True

    def create_clicked(self, sender, args):
        del sender, args
        source_id = _combo_key(self.source_cb)
        if source_id is None:
            return
        self.result = source_id
        self.Close()

    def cancel_clicked(self, sender, args):
        del sender, args
        self.Close()


class RevisionFilterRow(object):
    def __init__(self, revision, is_selected):
        self.revision_id = revision.get("id")
        self.sequence = revision.get("sequence")
        self.number = revision.get("number") or u""
        self.description = revision.get("description") or u""
        self.is_selected = bool(is_selected)


class FilterByRevisionWindow(forms.WPFWindow):
    def __init__(self, xaml_file_name, revision_rows, selected_ids):
        self._is_ready = False
        self.result = None
        forms.WPFWindow.__init__(self, xaml_file_name)
        self._rows = []
        for revision in revision_rows:
            checked = (not selected_ids) or \
                (revision.get("id") in selected_ids)
            self._rows.append(RevisionFilterRow(revision, checked))
        self.revisions_dg.ItemsSource = self._rows
        self._is_ready = True

    def _set_all(self, value):
        self._rows = [RevisionFilterRow(
            {"id": row.revision_id, "sequence": row.sequence,
             "number": row.number, "description": row.description},
            value) for row in self._rows]
        self.revisions_dg.ItemsSource = None
        self.revisions_dg.ItemsSource = self._rows

    def select_all_clicked(self, sender, args):
        del sender, args
        self._set_all(True)

    def clear_all_clicked(self, sender, args):
        del sender, args
        self._set_all(False)

    def ok_clicked(self, sender, args):
        del sender, args
        self.result = set(row.revision_id for row in self._rows
                          if row.is_selected)
        self.Close()

    def cancel_clicked(self, sender, args):
        del sender, args
        self.Close()


class FilterByParameterWindow(forms.WPFWindow):
    """Native-schedule-style AND rules with source-value choices."""

    def __init__(self, xaml_file_name, field_options, value_options,
                 current_rules,
                 add_params_checked):
        self._is_ready = False
        self.result = None
        self._field_options = list(field_options or [])
        self._value_options = value_options or {}
        forms.WPFWindow.__init__(self, xaml_file_name)
        self._rule_rows = []
        current_rules = list(current_rules or [])
        for pos in range(max(1, len(current_rules))):
            rule = current_rules[pos] if pos < len(current_rules) else None
            self._rule_rows.append(self._build_rule_row(rule))
        self.addparams_cb.IsChecked = bool(add_params_checked)
        self._is_ready = True

    def _populate_value_choices(self, value_cb, field_key, text=None):
        if text is None:
            text = value_cb.Text or u""
        value_cb.Items.Clear()
        for value in self._value_options.get(field_key, []):
            value_cb.Items.Add(value)
        value_cb.Text = text

    def _build_rule_row(self, rule):
        panel = StackPanel()
        panel.Orientation = Orientation.Horizontal
        panel.Margin = Thickness(0, 3, 0, 3)

        field_cb = ComboBox()
        field_cb.Width = 240.0
        _add_combo_item(field_cb, "(none)", None)
        for key, label in self._field_options:
            _add_combo_item(field_cb, label, key)
        op_cb = ComboBox()
        op_cb.Width = 170.0
        op_cb.Margin = Thickness(8, 0, 0, 0)
        for op_key, op_label in state.FILTER_OPS:
            _add_combo_item(op_cb, op_label, op_key)
        value_cb = ComboBox()
        value_cb.Width = 220.0
        value_cb.Margin = Thickness(8, 0, 0, 0)
        value_cb.IsEditable = True

        def field_changed(sender, args):
            del sender, args
            self._populate_value_choices(value_cb, _combo_key(field_cb))
        field_cb.SelectionChanged += field_changed

        def op_changed(sender, args):
            del sender, args
            op_key = _combo_key(op_cb)
            value_cb.IsEnabled = op_key not in state.FILTER_OPS_NO_VALUE
        op_cb.SelectionChanged += op_changed

        if rule is not None:
            _select_combo_key(field_cb, rule[0])
            _select_combo_key(op_cb, rule[1])
            self._populate_value_choices(
                value_cb, rule[0], u"{0}".format(rule[2] or u""))
        else:
            field_cb.SelectedIndex = 0
            op_cb.SelectedIndex = 0
        op_changed(None, None)

        panel.Children.Add(field_cb)
        panel.Children.Add(op_cb)
        panel.Children.Add(value_cb)
        self.rules_sp.Children.Add(panel)
        return (field_cb, op_cb, value_cb)

    def add_filter_clicked(self, sender, args):
        del sender, args
        self._rule_rows.append(self._build_rule_row(None))

    def clear_clicked(self, sender, args):
        del sender, args
        for field_cb, op_cb, value_cb in self._rule_rows:
            field_cb.SelectedIndex = 0
            op_cb.SelectedIndex = 0
            value_cb.Text = u""

    def ok_clicked(self, sender, args):
        del sender, args
        rules = []
        for field_cb, op_cb, value_cb in self._rule_rows:
            field_key = _combo_key(field_cb)
            op_key = _combo_key(op_cb)
            if field_key is None or op_key is None:
                continue
            rules.append((field_key, op_key, value_cb.Text or u""))
        self.result = (rules, bool(self.addparams_cb.IsChecked))
        self.Close()

    def cancel_clicked(self, sender, args):
        del sender, args
        self.Close()


class SortWindow(forms.WPFWindow):
    def __init__(self, xaml_file_name, field_options, current_levels):
        self._is_ready = False
        self.result = None
        self._field_options = list(field_options or [])
        forms.WPFWindow.__init__(self, xaml_file_name)
        self._level_rows = []
        current_levels = list(current_levels or [])
        for pos in range(max(1, len(current_levels))):
            level = current_levels[pos] if pos < len(current_levels) else None
            self._level_rows.append(
                self._build_level_row(self._field_options, level, pos))
        self._is_ready = True

    def _build_level_row(self, field_options, level, pos):
        panel = StackPanel()
        panel.Orientation = Orientation.Horizontal
        panel.Margin = Thickness(0, 3, 0, 3)
        field_cb = ComboBox()
        field_cb.Width = 280.0
        label = "Sort by:" if pos == 0 else "Then by:"
        _add_combo_item(field_cb, "(none)", None)
        for key, option_label in field_options:
            _add_combo_item(field_cb, option_label, key)
        direction_cb = ComboBox()
        direction_cb.Width = 150.0
        direction_cb.Margin = Thickness(8, 0, 0, 0)
        _add_combo_item(direction_cb, "Ascending", True)
        _add_combo_item(direction_cb, "Descending", False)
        direction_cb.SelectedIndex = 0
        if level is not None:
            _select_combo_key(field_cb, level[0])
            _select_combo_key(direction_cb, bool(level[1]))
        else:
            field_cb.SelectedIndex = 0
        from System.Windows.Controls import TextBlock as WpfTextBlock
        caption = WpfTextBlock()
        caption.Text = label
        caption.Width = 60.0
        caption.Margin = Thickness(0, 4, 8, 0)
        panel.Children.Add(caption)
        panel.Children.Add(field_cb)
        panel.Children.Add(direction_cb)
        self.levels_sp.Children.Add(panel)
        return (field_cb, direction_cb)

    def add_sort_level_clicked(self, sender, args):
        del sender, args
        self._level_rows.append(self._build_level_row(
            self._field_options, None, len(self._level_rows)))

    def clear_clicked(self, sender, args):
        del sender, args
        for field_cb, direction_cb in self._level_rows:
            field_cb.SelectedIndex = 0
            direction_cb.SelectedIndex = 0

    def ok_clicked(self, sender, args):
        del sender, args
        levels = []
        for field_cb, direction_cb in self._level_rows:
            field_key = _combo_key(field_cb)
            if field_key is None:
                continue
            ascending = _combo_key(direction_cb)
            levels.append((field_key, bool(ascending)))
        self.result = levels
        self.Close()

    def cancel_clicked(self, sender, args):
        del sender, args
        self.Close()


class SavePrintSetWindow(forms.WPFWindow):
    def __init__(self, xaml_file_name, existing_names, sheet_count):
        self._is_ready = False
        self.result = None
        forms.WPFWindow.__init__(self, xaml_file_name)
        self.summary_tb.Text = \
            "{0} checked sheet(s) will be saved in display order.".format(
                sheet_count)
        for name in existing_names:
            self.name_cb.Items.Add(name)
        self._is_ready = True

    def ok_clicked(self, sender, args):
        del sender, args
        name = u"{0}".format(self.name_cb.Text or u"").strip()
        if not name:
            forms.alert("Enter or pick a print set name.",
                        title="Save Print Set")
            return
        self.result = name
        self.Close()

    def cancel_clicked(self, sender, args):
        del sender, args
        self.Close()


class CopySheetInfoWindow(forms.WPFWindow):
    def __init__(self, xaml_file_name, source_options, target_count):
        self._is_ready = False
        self.result = None
        forms.WPFWindow.__init__(self, xaml_file_name)
        self.targets_tb.Text = \
            "Copies info onto the {0} selected sheet(s).".format(target_count)
        for key, label in source_options:
            _add_combo_item(self.source_cb, label, key)
        if source_options:
            self.source_cb.SelectedIndex = 0
        self._is_ready = True

    def ok_clicked(self, sender, args):
        del sender, args
        source_key = _combo_key(self.source_cb)
        if source_key is None:
            return
        flags = (bool(self.sheetinfo_cb.IsChecked),
                 bool(self.tbinfo_cb.IsChecked),
                 bool(self.detailing_cb.IsChecked),
                 bool(self.withviews_cb.IsChecked))
        if not any(flags):
            forms.alert("Pick at least one duplicate option.",
                        title="Copy Sheet Info")
            return
        self.result = (source_key,) + flags
        self.Close()

    def cancel_clicked(self, sender, args):
        del sender, args
        self.Close()


class SearchReplacePreviewRow(object):
    def __init__(self, sheet, column, old_value, new_value):
        self.sheet = sheet
        self.column = column
        self.old_value = old_value
        self.new_value = new_value


class SearchReplaceWindow(forms.WPFWindow):
    """plan_provider(find, replace, match_case) -> [(row, column, old, new)]"""

    def __init__(self, xaml_file_name, plan_provider):
        self._is_ready = False
        self.result = None
        self._plan_provider = plan_provider
        self._plan = []
        forms.WPFWindow.__init__(self, xaml_file_name)
        self._is_ready = True

    def preview_clicked(self, sender, args):
        del sender, args
        find_text = self.find_tb.Text or u""
        if not find_text:
            forms.alert("Enter a search text first.",
                        title="Search & Replace")
            return
        self._plan = self._plan_provider(
            find_text, self.replace_tb.Text or u"",
            bool(self.matchcase_cb.IsChecked))
        preview = [SearchReplacePreviewRow(
            row.number, column.header, old, new)
            for row, column, old, new in self._plan]
        self.preview_dg.ItemsSource = None
        self.preview_dg.ItemsSource = preview
        self.count_tb.Text = "{0} replacement(s) found".format(len(preview))
        self.ok_b.IsEnabled = bool(preview)

    def ok_clicked(self, sender, args):
        del sender, args
        if not self._plan:
            return
        self.result = list(self._plan)
        self.Close()

    def cancel_clicked(self, sender, args):
        del sender, args
        self.Close()
