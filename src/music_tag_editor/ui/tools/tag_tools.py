"""Tools ▸ Tags from File Names… and Tools ▸ Tag Tools… (case, find & replace, spaces,
track numbers)."""

from __future__ import annotations

import os
import re
from collections.abc import Callable, Mapping
from typing import Any

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QSpinBox,
    QStackedWidget,
    QWidget,
)

from ...core.edits import FileEdit
from ...core.patterns import PARSE_FIELDS, PARSE_PRESETS, compile_parser, parse_filename
from ...core.tags import normalize_value
from ...core.textops import CaseStyle, change_case, clean_whitespace, find_replace, number_tracks
from ...core.track import Field, Track
from .base import PatternField, PreviewRow, ScopeChooser, ToolDialog, ToolHost

TEXT_FIELDS = (
    Field.TITLE,
    Field.ARTIST,
    Field.ALBUM,
    Field.ALBUMARTIST,
    Field.GENRE,
    Field.COMPOSER,
    Field.COMMENT,
)


def describe(changes: Mapping[Field, str]) -> str:
    return " · ".join(f"{f.label}: {v or '(empty)'}" for f, v in changes.items())


def _same(field: Field, a: str, b: str) -> bool:
    try:
        return normalize_value(field, a) == normalize_value(field, b)
    except ValueError:
        return a == b


def _rows_and_edits(
    tracks: list[Track],
    compute: Callable[[Track], dict[Field, str] | str],
    label: Callable[[Track], str] = lambda t: t.filename,
) -> tuple[list[PreviewRow], list[FileEdit]]:
    """Run *compute* per track (a dict of new values, or a reason to skip as text)."""
    rows: list[PreviewRow] = []
    edits: list[FileEdit] = []
    for t in tracks:
        if t.error:
            rows.append(PreviewRow(label(t), "", "skipped", "Unreadable file"))
            continue
        outcome = compute(t)
        if isinstance(outcome, str):
            rows.append(PreviewRow(label(t), "", "skipped", outcome))
            continue
        changes = {f: v for f, v in outcome.items() if not _same(f, v, t.tag(f))}
        if not changes:
            rows.append(PreviewRow(label(t), "", "unchanged"))
            continue
        edits.append(FileEdit(t.path, dict(changes)))
        rows.append(PreviewRow(label(t), describe(changes)))
    return rows, edits


class TagsFromFilenameDialog(ToolDialog):
    verb = "updated"
    apply_label = "Write Tags"
    preview_headers = ("File name", "New tags")

    def __init__(self, host: ToolHost, parent: QWidget | None = None) -> None:
        super().__init__(host, "Tags from File Names", parent)
        self._selected = host.selected_tracks()
        self._all = host.all_tracks()
        self.scope = ScopeChooser(len(self._selected), len(self._all), parent=self)
        history = host.settings.history("parse")
        fields = [name for name in PARSE_FIELDS if name != "year"] + ["ignore"]
        self.pattern = PatternField(PARSE_PRESETS, fields, history, self)
        self.pattern.set_text(history[0] if history else PARSE_PRESETS[0][1])
        self.only_empty = QCheckBox("Only fill in tags that are empty", self)
        hint = (
            "Use {ignore} for parts to skip. Add folders with a slash, e.g. "
            "{artist}/{album}/{track} - {title}."
        )
        self.options.addRow("Apply to", self.scope)
        self.options.addRow("Pattern", self.pattern)
        self.options.addRow("", self._hint(hint))
        self.options.addRow("", self.only_empty)
        self.scope.changed.connect(self.schedule_refresh)
        self.pattern.changed.connect(self.schedule_refresh)
        self.only_empty.toggled.connect(self.schedule_refresh)

    def _hint(self, text: str) -> QWidget:
        label = QLabel(text, self)
        label.setWordWrap(True)
        return label

    def plan(self) -> Callable[[], tuple[list[PreviewRow], Any]]:
        template = self.pattern.text().strip()
        if not template:
            raise ValueError("Enter a pattern that describes your file names.")
        compile_parser(template)  # raises for invalid patterns
        depth = template.replace("\\", "/").count("/")
        tracks = list(self._selected if self.scope.use_selection() else self._all)
        only_empty = self.only_empty.isChecked()

        def subject(t: Track) -> str:
            parts = os.path.normpath(os.path.splitext(t.path)[0]).split(os.sep)
            return "/".join(parts[-(depth + 1) :])

        def compute(t: Track) -> dict[Field, str] | str:
            parsed = parse_filename(template, subject(t))
            if parsed is None:
                return "Does not match the pattern"
            result: dict[Field, str] = {}
            for field, value in parsed.items():
                if only_empty and t.tag(field):
                    continue
                try:
                    normalize_value(field, value)
                except ValueError as exc:
                    return f"{field.label}: {exc}"
                result[field] = value
            return result

        return lambda: _rows_and_edits(tracks, compute, subject)

    def apply(self, payload: Any) -> None:
        self.host.settings.remember("parse", self.pattern.text().strip())
        self.host.run_tag_edits(payload, "Tags from file names")


class TagToolsDialog(ToolDialog):
    verb = "updated"
    apply_label = "Apply"
    preview_headers = ("File", "Changes")

    def __init__(self, host: ToolHost, parent: QWidget | None = None) -> None:
        super().__init__(host, "Tag Tools", parent)
        self._selected = host.selected_tracks()
        self._all = host.all_tracks()
        self.scope = ScopeChooser(len(self._selected), len(self._all), parent=self)
        self.action = QComboBox(self)
        for label in (
            "Change capitalization",
            "Find and replace",
            "Clean up spaces",
            "Number tracks",
        ):
            self.action.addItem(label)
        self.pages = QStackedWidget(self)

        # Case
        case_page = QWidget(self)
        case_layout = QGridLayout(case_page)
        case_layout.setContentsMargins(0, 0, 0, 0)
        self.case_style = QComboBox(case_page)
        for style in CaseStyle:
            self.case_style.addItem(style.value, style)
        case_layout.addWidget(self.case_style, 0, 0, 1, 4)
        self.case_fields = self._field_boxes(case_page, case_layout, row=1, checked={Field.TITLE})

        # Find & replace
        replace_page = QWidget(self)
        replace_layout = QGridLayout(replace_page)
        replace_layout.setContentsMargins(0, 0, 0, 0)
        self.replace_field = QComboBox(replace_page)
        self.replace_field.addItem("All text fields", None)
        for field in TEXT_FIELDS:
            self.replace_field.addItem(field.label, field)
        self.find_text = QLineEdit(replace_page)
        self.find_text.setPlaceholderText("Find")
        self.replace_text = QLineEdit(replace_page)
        self.replace_text.setPlaceholderText("Replace with")
        self.use_regex = QCheckBox("Regular expression", replace_page)
        self.match_case = QCheckBox("Match case", replace_page)
        replace_layout.addWidget(self.replace_field, 0, 0)
        replace_layout.addWidget(self.find_text, 0, 1)
        replace_layout.addWidget(self.replace_text, 0, 2)
        flags = QHBoxLayout()
        flags.addWidget(self.use_regex)
        flags.addWidget(self.match_case)
        flags.addStretch(1)
        replace_layout.addLayout(flags, 1, 0, 1, 3)

        # Whitespace
        space_page = QWidget(self)
        space_layout = QGridLayout(space_page)
        space_layout.setContentsMargins(0, 0, 0, 0)
        self.space_fields = self._field_boxes(space_page, space_layout, row=0, checked=TEXT_FIELDS)

        # Numbering
        number_page = QWidget(self)
        number_layout = QHBoxLayout(number_page)
        number_layout.setContentsMargins(0, 0, 0, 0)
        self.per_album = QCheckBox("Restart for each album and disc", number_page)
        self.per_album.setChecked(True)
        self.set_total = QCheckBox("Set total tracks", number_page)
        self.set_total.setChecked(True)
        self.start = QSpinBox(number_page)
        self.start.setRange(1, 999)  # track numbers start at 1 (see normalize_value)
        self.start.setValue(1)
        self.start.setPrefix("Start at ")
        for w in (self.per_album, self.set_total, self.start):
            number_layout.addWidget(w)
        number_layout.addStretch(1)

        for page in (case_page, replace_page, space_page, number_page):
            self.pages.addWidget(page)
        self.action.currentIndexChanged.connect(self.pages.setCurrentIndex)

        self.options.addRow("Apply to", self.scope)
        self.options.addRow("Action", self.action)
        self.options.addRow("", self.pages)
        for signal in (
            self.scope.changed,
            self.action.currentIndexChanged,
            self.case_style.currentIndexChanged,
            self.replace_field.currentIndexChanged,
            self.find_text.textChanged,
            self.replace_text.textChanged,
            self.use_regex.toggled,
            self.match_case.toggled,
            self.per_album.toggled,
            self.set_total.toggled,
            self.start.valueChanged,
        ):
            signal.connect(self.schedule_refresh)
        for box in [*self.case_fields.values(), *self.space_fields.values()]:
            box.toggled.connect(self.schedule_refresh)

    def _field_boxes(
        self, parent: QWidget, layout: QGridLayout, row: int, checked: Any
    ) -> dict[Field, QCheckBox]:
        boxes: dict[Field, QCheckBox] = {}
        for i, field in enumerate(TEXT_FIELDS):
            box = QCheckBox(field.label, parent)
            box.setChecked(field in checked)
            layout.addWidget(box, row + i // 4, i % 4)
            boxes[field] = box
        return boxes

    def plan(self) -> Callable[[], tuple[list[PreviewRow], Any]]:
        tracks = list(self._selected if self.scope.use_selection() else self._all)
        action = self.action.currentIndex()
        self.verb = "updated"

        if action == 0:
            fields = [f for f, b in self.case_fields.items() if b.isChecked()]
            style = CaseStyle(self.case_style.currentData())
            if not fields:
                raise ValueError("Choose at least one field.")

            def case(t: Track) -> dict[Field, str] | str:
                return {f: change_case(t.tag(f), style) for f in fields if t.tag(f)}

            return lambda: _rows_and_edits(tracks, case)

        if action == 1:
            find, replace = self.find_text.text(), self.replace_text.text()
            if not find:
                raise ValueError("Enter the text to find.")
            use_regex, match_case = self.use_regex.isChecked(), self.match_case.isChecked()
            if use_regex:
                try:
                    re.compile(find)
                except re.error as exc:
                    raise ValueError(f"Invalid regular expression: {exc}") from exc
            chosen = self.replace_field.currentData()  # Qt hands a StrEnum back as plain str
            fields = [Field(chosen)] if chosen is not None else list(TEXT_FIELDS)

            def replace_all(t: Track) -> dict[Field, str] | str:
                result: dict[Field, str] = {}
                for f in fields:
                    if t.tag(f):
                        result[f] = find_replace(
                            t.tag(f), find, replace, use_regex=use_regex, match_case=match_case
                        )
                return result

            return lambda: _rows_and_edits(tracks, replace_all)

        if action == 2:
            fields = [f for f, b in self.space_fields.items() if b.isChecked()]
            if not fields:
                raise ValueError("Choose at least one field.")

            def spaces(t: Track) -> dict[Field, str] | str:
                return {f: clean_whitespace(t.tag(f)) for f in fields if t.tag(f)}

            return lambda: _rows_and_edits(tracks, spaces)

        per_album, set_total, start = (
            self.per_album.isChecked(),
            self.set_total.isChecked(),
            self.start.value(),
        )
        readable = [t for t in tracks if not t.error]
        numbers = number_tracks(readable, per_album=per_album, set_total=set_total, start=start)

        def number(t: Track) -> dict[Field, str] | str:
            return dict(numbers.get(t.path, {}))

        return lambda: _rows_and_edits(tracks, number)

    def apply(self, payload: Any) -> None:
        self.host.run_tag_edits(payload, self.action.currentText())
