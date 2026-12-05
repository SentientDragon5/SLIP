"""
SLIP Text Editor: Professional Declarative YAML Code Editor.
Features:
- Line numbers gutter with active line accent
- Active line background highlighting
- Smart YAML auto-indentation (indent on ':', tab/shift-tab block indent/dedent, 2-space soft tabs)
- Standard code editor features: syntax highlighting, auto-closing brackets/quotes, Ctrl+/ comment toggle, Ctrl+D duplicate
- Real-time bi-directional synchronization with backend LayerTree model
"""

import re
import yaml
from PySide6.QtCore import Qt, QTimer, Signal, QRect, QSize, QRegularExpression
from PySide6.QtGui import (
    QFont, QTextCursor, QColor, QKeySequence, QShortcut,
    QPainter, QTextFormat, QTextCharFormat, QSyntaxHighlighter
)
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPlainTextEdit,
    QLabel, QPushButton, QTextEdit, QListWidget, QListWidgetItem,
    QFrame
)
from slip.core.layer_tree import LayerTree
from slip.ui.theme import (
    COLOR_BG_DARK, COLOR_BG_PANEL, COLOR_BG_INPUT, COLOR_BG_HOVER,
    COLOR_BORDER, COLOR_BORDER_FOCUS, COLOR_HIGHLIGHT, COLOR_SELECTION,
    COLOR_TEXT_PRIMARY, COLOR_TEXT_SECONDARY, COLOR_TEXT_MUTED,
    COLOR_WARNING, COLOR_WARNING_BG, COLOR_WARNING_BORDER, COLOR_INFO,
    CODE_EDITOR_STYLE, ERROR_PANEL_STYLE, ERROR_LIST_STYLE, ERROR_BADGE_STYLE,
    BUTTON_PRIMARY_STYLE, BUTTON_STYLE,
    SYNTAX_PALETTE
)


class LineNumberArea(QWidget):
    """Gutter widget displaying line numbers synchronized with the code editor."""

    def __init__(self, editor: "YamlCodeEditor"):
        super().__init__(editor)
        self.code_editor = editor

    def sizeHint(self) -> QSize:
        return QSize(self.code_editor.line_number_area_width(), 0)

    def paintEvent(self, event):
        self.code_editor.line_number_area_paint_event(event)


class YamlSyntaxHighlighter(QSyntaxHighlighter):
    """Syntax highlighter for YAML with SLIP modern dark theme palette."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.rules = []

        def fmt(color: str, bold: bool = False, italic: bool = False) -> QTextCharFormat:
            f = QTextCharFormat()
            f.setForeground(QColor(color))
            if bold:
                f.setFontWeight(QFont.Bold)
            if italic:
                f.setFontItalic(True)
            return f

        # 1. Keys (e.g. 'document:', 'layers:', 'exposure:') -> Studio Blue
        self.rules.append((
            QRegularExpression(r"^\s*(-?\s*)([a-zA-Z0-9_\-]+)\s*:"),
            fmt(SYNTAX_PALETTE["key"], bold=True)
        ))
        self.rules.append((
            QRegularExpression(r"\b([a-zA-Z0-9_\-]+)\s*:"),
            fmt(SYNTAX_PALETTE["key"], bold=True)
        ))

        # 2. List bullet '-'
        self.rules.append((
            QRegularExpression(r"^\s*-\s+"),
            fmt(SYNTAX_PALETTE["bullet"], bold=True)
        ))

        # 3. Numeric values (integers, floats, negative values)
        self.rules.append((
            QRegularExpression(r"\b-?[0-9]+(\.[0-9]+)?\b"),
            fmt(SYNTAX_PALETTE["number"])
        ))

        # 4. Booleans & Null
        self.rules.append((
            QRegularExpression(r"\b(true|false|null|True|False|None)\b"),
            fmt(SYNTAX_PALETTE["boolean"], bold=True)
        ))

        # 5. Strings ("..." or '...')
        self.rules.append((
            QRegularExpression(r'"[^"\\]*(\\.[^"\\]*)*"'),
            fmt(SYNTAX_PALETTE["string"])
        ))
        self.rules.append((
            QRegularExpression(r"'[^'\\]*(\\.[^'\\]*)*'"),
            fmt(SYNTAX_PALETTE["string"])
        ))

        # 6. Comments (# ...)
        self.rules.append((
            QRegularExpression(r"#[^\n]*"),
            fmt(SYNTAX_PALETTE["comment"], italic=True)
        ))

    def highlightBlock(self, text: str):
        for pattern, format_rule in self.rules:
            match_it = pattern.globalMatch(text)
            while match_it.hasNext():
                match = match_it.next()
                self.setFormat(match.capturedStart(), match.capturedLength(), format_rule)


class YamlCodeEditor(QPlainTextEdit):
    """Full-featured code editor with line numbers, line highlight, and smart YAML indentation."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setLineWrapMode(QPlainTextEdit.NoWrap)

        font = QFont()
        font.setFamilies(["Cascadia Code", "Consolas", "Courier New", "monospace"])
        font.setPointSize(10)
        font.setStyleHint(QFont.Monospace)
        self.setFont(font)
        self.setTabStopDistance(self.fontMetrics().horizontalAdvance(' ') * 2)

        self.setStyleSheet(CODE_EDITOR_STYLE)

        # Components
        self._error_line: int | None = None
        self.line_number_area = LineNumberArea(self)
        self.highlighter = YamlSyntaxHighlighter(self.document())

        self.blockCountChanged.connect(self.update_line_number_area_width)
        self.updateRequest.connect(self.update_line_number_area)
        self.cursorPositionChanged.connect(self.highlight_current_line)

        self.update_line_number_area_width(0)
        self.highlight_current_line()

    def set_error_line(self, line: int | None):
        """Set or clear the highlighted error line in the editor and gutter."""
        self._error_line = line
        self.highlight_current_line()
        self.line_number_area.update()

    def clear_error_line(self):
        """Clear error line highlight."""
        self.set_error_line(None)

    def go_to_line_and_col(self, line: int | None, col: int | None = 1):
        """Navigate cursor to 1-indexed line and column, ensuring visibility and focusing."""
        if line is None:
            return
        target_line = max(1, min(line, self.blockCount()))
        target_col = max(1, col or 1)

        block = self.document().findBlockByNumber(target_line - 1)
        if block.isValid():
            cursor = QTextCursor(block)
            col_offset = min(target_col - 1, max(0, block.length() - 1))
            cursor.setPosition(block.position() + col_offset)
            self.setTextCursor(cursor)
            self.ensureCursorVisible()
            self.setFocus()
            self.set_error_line(target_line)

    def line_number_area_width(self) -> int:
        digits = max(1, len(str(max(1, self.blockCount()))))
        # Width: digits plus padding
        return 16 + self.fontMetrics().horizontalAdvance('9') * digits

    def update_line_number_area_width(self, _):
        self.setViewportMargins(self.line_number_area_width(), 0, 0, 0)

    def update_line_number_area(self, rect: QRect, dy: int):
        if dy:
            self.line_number_area.scroll(0, dy)
        else:
            self.line_number_area.update(0, rect.y(), self.line_number_area.width(), rect.height())
        if rect.contains(self.viewport().rect()):
            self.update_line_number_area_width(0)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        cr = self.contentsRect()
        self.line_number_area.setGeometry(QRect(cr.left(), cr.top(), self.line_number_area_width(), cr.height()))

    def line_number_area_paint_event(self, event):
        painter = QPainter(self.line_number_area)
        painter.fillRect(event.rect(), QColor(COLOR_BG_INPUT))
        painter.setPen(QColor(COLOR_BORDER))
        painter.drawLine(self.line_number_area.width() - 1, event.rect().top(), self.line_number_area.width() - 1, event.rect().bottom())

        block = self.firstVisibleBlock()
        block_number = block.blockNumber()
        top = int(self.blockBoundingGeometry(block).translated(self.contentOffset()).top())
        bottom = top + int(self.blockBoundingRect(block).height())
        current_line = self.textCursor().blockNumber()

        while block.isValid() and top <= event.rect().bottom():
            if block.isVisible() and bottom >= event.rect().top():
                line_idx = block_number + 1
                number = str(line_idx)
                is_current = (block_number == current_line)
                is_error = (self._error_line is not None and line_idx == self._error_line)

                if is_error:
                    # Draw red accent bar on gutter left edge
                    painter.fillRect(0, top + 1, 3, self.fontMetrics().height() - 2, QColor(COLOR_WARNING))
                    painter.setPen(QColor(COLOR_WARNING))
                    err_font = QFont(self.font())
                    err_font.setBold(True)
                    painter.setFont(err_font)
                else:
                    painter.setPen(QColor(COLOR_HIGHLIGHT) if is_current else QColor(COLOR_TEXT_MUTED))
                    painter.setFont(self.font())

                painter.drawText(0, top, self.line_number_area.width() - 8, self.fontMetrics().height(), Qt.AlignRight, number)

            block = block.next()
            top = bottom
            bottom = top + int(self.blockBoundingRect(block).height())
            block_number += 1

    def highlight_current_line(self):
        extra_selections = []
        if not self.isReadOnly():
            # 1. Current cursor line selection
            selection = QTextEdit.ExtraSelection()
            line_color = QColor(COLOR_BG_HOVER)
            selection.format.setBackground(line_color)
            selection.format.setProperty(QTextFormat.FullWidthSelection, True)
            selection.cursor = self.textCursor()
            selection.cursor.clearSelection()
            extra_selections.append(selection)

            # 2. Error line selection (soft red tint across the line)
            if self._error_line is not None and 1 <= self._error_line <= self.blockCount():
                err_block = self.document().findBlockByNumber(self._error_line - 1)
                if err_block.isValid():
                    err_sel = QTextEdit.ExtraSelection()
                    err_sel.format.setBackground(QColor(COLOR_WARNING_BG))
                    err_sel.format.setProperty(QTextFormat.FullWidthSelection, True)
                    err_sel.cursor = QTextCursor(err_block)
                    err_sel.cursor.clearSelection()
                    extra_selections.append(err_sel)

        self.setExtraSelections(extra_selections)
        self.line_number_area.update()

    # -------------------------------------------------------------------------
    # Standard Code Editor Features: Indentation, Auto-pair, Shortcuts
    # -------------------------------------------------------------------------

    def keyPressEvent(self, event):
        key = event.key()
        mod = event.modifiers()
        cursor = self.textCursor()

        # 1. Comment Toggle: Ctrl + /
        if key == Qt.Key_Slash and mod == Qt.ControlModifier:
            self._toggle_comment()
            event.accept()
            return

        # 2. Duplicate Line: Ctrl + D
        if key == Qt.Key_D and mod == Qt.ControlModifier:
            self._duplicate_line()
            event.accept()
            return

        # 3. Smart Indentation: Return / Enter
        if key in (Qt.Key_Return, Qt.Key_Enter):
            self._handle_enter()
            event.accept()
            return

        # 4. Tab / Shift+Tab (Indent / Dedent)
        if key == Qt.Key_Tab:
            if cursor.hasSelection():
                self._indent_selection(2)
            else:
                cursor.insertText("  ")
            event.accept()
            return

        if key == Qt.Key_Backtab:
            self._dedent_selection(2)
            event.accept()
            return

        # 5. Soft Backspace (delete 2 spaces if indented)
        if key == Qt.Key_Backspace and not cursor.hasSelection() and mod == Qt.NoModifier:
            block_text = cursor.block().text()
            col = cursor.positionInBlock()
            preceding = block_text[:col]
            if preceding and preceding.isspace() and col % 2 == 0 and preceding.endswith("  "):
                cursor.deletePreviousChar()
                cursor.deletePreviousChar()
                event.accept()
                return

        # 6. Auto-pairing brackets and quotes
        pair_map = {'[': ']', '{': '}', '(': ')', '"': '"', "'": "'"}
        char = event.text()
        if char in pair_map and not cursor.hasSelection():
            # Check if next char is already the closing char to step over
            block_text = cursor.block().text()
            col = cursor.positionInBlock()
            closing = pair_map[char]

            # If typing quote and already on quote, step over
            if char in ('"', "'") and col < len(block_text) and block_text[col] == char:
                cursor.movePosition(QTextCursor.Right)
                self.setTextCursor(cursor)
                event.accept()
                return

            cursor.insertText(char + closing)
            cursor.movePosition(QTextCursor.Left)
            self.setTextCursor(cursor)
            event.accept()
            return

        # Step over closing brackets
        if char in (']', '}', ')') and not cursor.hasSelection():
            block_text = cursor.block().text()
            col = cursor.positionInBlock()
            if col < len(block_text) and block_text[col] == char:
                cursor.movePosition(QTextCursor.Right)
                self.setTextCursor(cursor)
                event.accept()
                return

        super().keyPressEvent(event)

    def _handle_enter(self):
        """Auto-indent newline to match current block, plus smart list item property alignment."""
        cursor = self.textCursor()
        block_text = cursor.block().text()
        col = cursor.positionInBlock()
        preceding = block_text[:col]

        # 1. If user pressed enter on an empty bullet line (e.g. '  - '), delete bullet and dedent
        m_empty_bullet = re.match(r"^(\s*)-\s*$", preceding)
        if m_empty_bullet:
            base_indent = m_empty_bullet.group(1)
            cursor.movePosition(QTextCursor.StartOfLine)
            cursor.movePosition(QTextCursor.EndOfLine, QTextCursor.KeepAnchor)
            cursor.insertText(base_indent)
            self.setTextCursor(cursor)
            return

        # 2. Check if line starts a list item (e.g. '  - name: ...')
        m_item = re.match(r"^(\s*)-\s+", preceding)
        if m_item:
            base_indent = m_item.group(1)
            # Subsequent lines of this item align with the key after "- "
            indent = base_indent + "    " if preceding.rstrip().endswith(":") else base_indent + "  "
            cursor.insertText("\n" + indent)
            self.setTextCursor(cursor)
            return

        # 3. Standard indentation
        match = re.match(r"^(\s*)", block_text)
        indent = match.group(1) if match else ""
        if preceding.rstrip().endswith(":"):
            indent += "  "

        cursor.insertText("\n" + indent)
        self.setTextCursor(cursor)

    def _indent_selection(self, spaces: int = 2):
        """Indent all lines spanned by selection and keep selection active."""
        cursor = self.textCursor()
        start = cursor.selectionStart()
        end = cursor.selectionEnd()

        cursor.setPosition(start)
        cursor.movePosition(QTextCursor.StartOfLine)
        line_start_pos = cursor.position()
        cursor.setPosition(end, QTextCursor.KeepAnchor)
        cursor.movePosition(QTextCursor.EndOfLine, QTextCursor.KeepAnchor)

        selected_text = cursor.selectedText()
        lines = selected_text.split('\u2029')
        pad = " " * spaces
        new_lines = [pad + l for l in lines]
        new_text = '\u2029'.join(new_lines)
        cursor.insertText(new_text)

        cursor.setPosition(line_start_pos)
        cursor.setPosition(line_start_pos + len(new_text), QTextCursor.KeepAnchor)
        self.setTextCursor(cursor)

    def _dedent_selection(self, spaces: int = 2):
        """Dedent current line or all lines spanned by selection and keep selection active."""
        cursor = self.textCursor()
        start = cursor.selectionStart()
        end = cursor.selectionEnd()

        cursor.setPosition(start)
        cursor.movePosition(QTextCursor.StartOfLine)
        line_start_pos = cursor.position()
        cursor.setPosition(end, QTextCursor.KeepAnchor)
        cursor.movePosition(QTextCursor.EndOfLine, QTextCursor.KeepAnchor)

        selected_text = cursor.selectedText()
        lines = selected_text.split('\u2029')
        pad = " " * spaces
        new_lines = []
        for l in lines:
            if l.startswith(pad):
                new_lines.append(l[spaces:])
            elif l.startswith(" "):
                new_lines.append(l.lstrip(" "))
            else:
                new_lines.append(l)
        new_text = '\u2029'.join(new_lines)
        cursor.insertText(new_text)

        cursor.setPosition(line_start_pos)
        cursor.setPosition(line_start_pos + len(new_text), QTextCursor.KeepAnchor)
        self.setTextCursor(cursor)

    def _toggle_comment(self):
        """Toggle # comment on current line or all lines spanned by selection."""
        cursor = self.textCursor()
        start = cursor.selectionStart()
        end = cursor.selectionEnd()

        cursor.setPosition(start)
        cursor.movePosition(QTextCursor.StartOfLine)
        line_start_pos = cursor.position()
        cursor.setPosition(end, QTextCursor.KeepAnchor)
        cursor.movePosition(QTextCursor.EndOfLine, QTextCursor.KeepAnchor)

        selected_text = cursor.selectedText()
        lines = selected_text.split('\u2029')
        non_empty = [l for l in lines if l.strip()]
        all_commented = bool(non_empty and all(l.lstrip().startswith("#") for l in non_empty))

        new_lines = []
        for l in lines:
            if not l.strip():
                new_lines.append(l)
            elif all_commented:
                # Remove comment
                idx = l.find("#")
                if idx >= 0:
                    rest = l[idx + 1:]
                    if rest.startswith(" "):
                        rest = rest[1:]
                    new_lines.append(l[:idx] + rest)
                else:
                    new_lines.append(l)
            else:
                # Add comment
                new_lines.append("# " + l)

        new_text = '\u2029'.join(new_lines)
        cursor.insertText(new_text)
        cursor.setPosition(line_start_pos)
        cursor.setPosition(line_start_pos + len(new_text), QTextCursor.KeepAnchor)
        self.setTextCursor(cursor)

    def _duplicate_line(self):
        """Duplicate current line directly beneath it."""
        cursor = self.textCursor()
        cursor.movePosition(QTextCursor.StartOfLine)
        cursor.movePosition(QTextCursor.EndOfLine, QTextCursor.KeepAnchor)
        line_text = cursor.selectedText()
        cursor.movePosition(QTextCursor.EndOfLine)
        cursor.insertText("\n" + line_text)
        self.setTextCursor(cursor)


class ErrorItemWidget(QWidget):
    """Rich card widget representing a single syntax or validation error in the problems list."""

    def __init__(self, err: dict, parent=None):
        super().__init__(parent)
        self.err = err
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setCursor(Qt.PointingHandCursor)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 6)
        layout.setSpacing(3)

        # Row 1: Line/Col Pill Badge + Problem Message + Error Type
        row1 = QHBoxLayout()
        row1.setContentsMargins(0, 0, 0, 0)
        row1.setSpacing(8)

        line = err.get("line")
        col = err.get("column")
        loc_str = f"Line {line}, Col {col}" if line is not None else "General"

        badge = QLabel(loc_str)
        badge.setStyleSheet(ERROR_BADGE_STYLE)
        row1.addWidget(badge)

        prob_text = err.get("problem") or err.get("message", "Error")
        problem_lbl = QLabel(prob_text)
        problem_lbl.setStyleSheet(f"color: {COLOR_TEXT_PRIMARY}; font-size: 11px; font-weight: 600;")
        problem_lbl.setWordWrap(True)
        row1.addWidget(problem_lbl, 1)

        err_type = err.get("type", "").upper()
        if err_type:
            type_lbl = QLabel(err_type)
            type_lbl.setStyleSheet(f"color: {COLOR_TEXT_SECONDARY}; font-size: 9px; font-weight: 700;")
            row1.addWidget(type_lbl)

        layout.addLayout(row1)

        # Row 2 (if context or snippet):
        context = err.get("context")
        snippet = err.get("snippet")
        sub_items = []
        if snippet:
            sub_items.append(f"Code: {snippet.strip()}")
        if context:
            sub_items.append(f"Context: {context.strip()}")

        if sub_items:
            sub_lbl = QLabel("  •  ".join(sub_items))
            sub_lbl.setStyleSheet(f"color: {COLOR_TEXT_MUTED}; font-size: 10px; font-family: Consolas, monospace;")
            sub_lbl.setWordWrap(True)
            layout.addWidget(sub_lbl)


class ErrorPanel(QFrame):
    """Problems / Diagnostics listing panel displaying structured YAML parsing and semantic errors."""
    errorSelected = Signal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("ErrorPanel")
        self.setStyleSheet(ERROR_PANEL_STYLE)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(4)

        # Header Bar
        header = QWidget()
        header.setFixedHeight(22)
        hl = QHBoxLayout(header)
        hl.setContentsMargins(6, 0, 4, 0)
        hl.setSpacing(6)

        self.title_lbl = QLabel("Problems (0)")
        self.title_lbl.setStyleSheet(f"color: {COLOR_WARNING}; font-size: 11px; font-weight: 700;")
        hl.addWidget(self.title_lbl, 1)

        hint_lbl = QLabel("Click an error to jump to line")
        hint_lbl.setStyleSheet(f"color: {COLOR_TEXT_MUTED}; font-size: 10px; font-style: italic;")
        hl.addWidget(hint_lbl)

        close_btn = QPushButton("X")
        close_btn.setFixedSize(18, 18)
        close_btn.setToolTip("Dismiss Problems panel")
        close_btn.setCursor(Qt.PointingHandCursor)
        close_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: transparent;
                border: none;
                color: {COLOR_TEXT_SECONDARY};
                font-size: 11px;
                font-weight: 700;
            }}
            QPushButton:hover {{
                color: #FFFFFF;
                background-color: {COLOR_BG_HOVER};
                border-radius: 3px;
            }}
        """)
        close_btn.clicked.connect(self.hide)
        hl.addWidget(close_btn)

        layout.addWidget(header)

        # Error List Widget
        self.list_widget = QListWidget()
        self.list_widget.setStyleSheet(ERROR_LIST_STYLE)
        self.list_widget.setMaximumHeight(140)
        self.list_widget.itemClicked.connect(self._on_item_clicked)
        layout.addWidget(self.list_widget)

    def set_errors(self, errors: list[dict]):
        self.list_widget.clear()
        if not errors:
            self.hide()
            return

        count = len(errors)
        err_word = "Problem" if count == 1 else "Problems"
        self.title_lbl.setText(f"{err_word} ({count})")

        for err in errors:
            item = QListWidgetItem()
            card = ErrorItemWidget(err)
            item.setSizeHint(card.sizeHint())
            self.list_widget.addItem(item)
            self.list_widget.setItemWidget(item, card)

        self.setVisible(True)

    def _on_item_clicked(self, item: QListWidgetItem):
        card = self.list_widget.itemWidget(item)
        if card and hasattr(card, "err"):
            self.errorSelected.emit(card.err)


class LayerTextEditor(QWidget):
    """Declarative YAML Text Editor dock widget interfacing directly with the backend LayerTree."""
    stateCommitted = Signal(str)
    parseStatusChanged = Signal(bool, int)
    autoSyncChanged = Signal(bool)

    def __init__(self, layer_tree: LayerTree, parent=None):
        super().__init__(parent)
        self.layer_tree = layer_tree
        self.setAttribute(Qt.WA_StyledBackground, True)

        self.auto_sync_enabled = True
        self._is_syncing_from_backend = False
        self._debounce_timer = QTimer(self)
        self._debounce_timer.setSingleShot(True)
        self._debounce_timer.timeout.connect(self._apply_text_to_backend)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(4)

        # Full-featured code editor
        self.editor = YamlCodeEditor(self)
        self.editor.textChanged.connect(self._on_text_edited)
        layout.addWidget(self.editor, 1)

        # Error / Problems List Panel (collapsed when clean)
        self.error_panel = ErrorPanel(self)
        self.error_panel.errorSelected.connect(self._on_error_selected)
        self.error_panel.hide()
        layout.addWidget(self.error_panel)

        # Bottom Bar: Status Label + Apply Button
        bottom_bar = QWidget()
        bottom_bar.setFixedHeight(26)
        bl = QHBoxLayout(bottom_bar)
        bl.setContentsMargins(4, 0, 4, 0)
        bl.setSpacing(6)

        self.status_lbl = QLabel("Synced")
        self.status_lbl.setCursor(Qt.PointingHandCursor)
        self.status_lbl.mousePressEvent = self._on_status_clicked
        self.status_lbl.setStyleSheet(f"color: {COLOR_HIGHLIGHT}; font-size: 11px; font-weight: 500;")
        bl.addWidget(self.status_lbl, 1)

        self.apply_btn = QPushButton("Apply")
        self.apply_btn.setFixedHeight(20)
        self.apply_btn.setToolTip("Apply YAML changes immediately (Ctrl+Enter)")
        self.apply_btn.setCursor(Qt.PointingHandCursor)
        self.apply_btn.setStyleSheet(BUTTON_PRIMARY_STYLE)
        self.apply_btn.clicked.connect(self._apply_text_to_backend)
        bl.addWidget(self.apply_btn)

        layout.addWidget(bottom_bar)

        # Ctrl+Enter shortcut to apply immediately
        apply_shortcut = QShortcut(QKeySequence("Ctrl+Return"), self.editor)
        apply_shortcut.activated.connect(self._apply_text_to_backend)

        # Debounce timer for backend sync on property tweaks (avoiding YAML dump on every slider tick)
        self._backend_sync_timer = QTimer(self)
        self._backend_sync_timer.setSingleShot(True)
        self._backend_sync_timer.timeout.connect(self._sync_from_backend)

        # Connect backend events
        self.layer_tree.topology_changed.connect(self._sync_from_backend)
        self.layer_tree.variables_changed.connect(self._sync_from_backend)
        self.layer_tree.active_output_changed.connect(lambda *_: self._sync_from_backend())
        self.layer_tree.node_modified.connect(lambda *_: self._backend_sync_timer.start(250))
        self.layer_tree.variable_value_changed.connect(lambda *_: self._backend_sync_timer.start(250))
        self.layer_tree.document_resized.connect(lambda w, h: self._sync_from_backend())
        self.layer_tree.document_bg_changed.connect(lambda c: self._sync_from_backend())

        # Initial population
        self._sync_from_backend()

    def _on_status_clicked(self, event=None):
        """Toggle Problems panel on clicking status bar."""
        if self.error_panel.list_widget.count() > 0:
            self.error_panel.setVisible(not self.error_panel.isVisible())

    def _on_error_selected(self, err: dict):
        """User clicked an error in the problems list -> jump to line/col."""
        line = err.get("line")
        col = err.get("column", 1) or 1
        if line is not None:
            self.editor.go_to_line_and_col(line, col)

    def _sync_from_backend(self, node=None):
        """Update editor text from backend canonical YAML if user is not actively editing."""
        if self._is_syncing_from_backend:
            return

        # If user is currently focused and typing in editor, don't overwrite their text!
        if self.editor.hasFocus():
            return

        self._is_syncing_from_backend = True
        try:
            yaml_text = self.layer_tree.to_yaml()
            cursor = self.editor.textCursor()
            pos = cursor.position()
            self.editor.setPlainText(yaml_text)
            cursor.setPosition(min(pos, len(yaml_text)))
            self.editor.setTextCursor(cursor)
            self._set_status_ok()
            self.error_panel.set_errors([])
            self.editor.clear_error_line()
        finally:
            self._is_syncing_from_backend = False

    def set_auto_sync(self, enabled: bool):
        """Set whether text edits automatically apply on typing or wait for manual apply."""
        self.auto_sync_enabled = bool(enabled)
        self.autoSyncChanged.emit(self.auto_sync_enabled)
        if self.auto_sync_enabled:
            # If there are unapplied changes, apply now
            self._apply_text_to_backend()
        else:
            self._debounce_timer.stop()
            self.status_lbl.setText("Auto Sync: OFF (Wait for Apply)")
            self.status_lbl.setStyleSheet(f"color: {COLOR_TEXT_SECONDARY}; font-size: 11px;")

    def reveal_problems_or_jump(self):
        """Show error list panel or jump to first problem line."""
        if self.error_panel.list_widget.count() > 0:
            self.error_panel.setVisible(True)
            item = self.error_panel.list_widget.item(0)
            if item:
                card = self.error_panel.list_widget.itemWidget(item)
                if card and hasattr(card, "err"):
                    self._on_error_selected(card.err)

    def _on_text_edited(self):
        """User modified text in the editor -> debounce apply if auto-sync enabled, else validate syntax."""
        if self._is_syncing_from_backend:
            return

        self._validate_syntax_live()

        if self.auto_sync_enabled:
            self.status_lbl.setText("Editing...")
            self.status_lbl.setStyleSheet(f"color: {COLOR_TEXT_SECONDARY}; font-size: 11px;")
            self._debounce_timer.start(400)
        else:
            self.status_lbl.setText("Unapplied Changes (Click Apply or Ctrl+Enter)")
            self.status_lbl.setStyleSheet(f"color: {COLOR_INFO}; font-size: 11px; font-weight: 500;")

    def _validate_syntax_live(self):
        """Lightweight live syntax validation while typing to update parse status."""
        text = self.editor.toPlainText().strip()
        if not text:
            return
        try:
            yaml.safe_load(text)
            self.parseStatusChanged.emit(True, 0)
        except yaml.YAMLError as e:
            pm = getattr(e, "problem_mark", None)
            line = (pm.line + 1) if pm else None
            self.parseStatusChanged.emit(False, 1)

    def set_yaml_text(self, text: str) -> bool:
        """Replace editor content with externally supplied, validated YAML and apply it.

        Used by the chat panel: nothing reaches the document unless PyYAML first
        parses the complete replacement into a mapping or list. Returns True when
        the document accepted the text, False when parsing or validation rejected it.
        """
        try:
            parsed = yaml.safe_load(text)
        except yaml.YAMLError:
            return False
        if not isinstance(parsed, (dict, list)):
            return False

        self._is_syncing_from_backend = True
        try:
            self.editor.setPlainText(text)
        finally:
            self._is_syncing_from_backend = False
        return self._apply_text_to_backend()

    def _apply_text_to_backend(self) -> bool:
        """Apply current text to backend LayerTree via diff-aware reconciliation."""
        self._debounce_timer.stop()
        text = self.editor.toPlainText().strip()
        if not text:
            return False

        ok, errors = self.layer_tree.apply_yaml(text)
        if ok:
            self.error_panel.set_errors([])
            self.editor.clear_error_line()
            self._set_status_ok()
            self.stateCommitted.emit("Edit YAML")
            return True
        else:
            if isinstance(errors, dict):
                errors = [errors]
            elif isinstance(errors, str):
                errors = [{"problem": errors, "line": None, "column": None}]
            elif not isinstance(errors, list):
                errors = [{"problem": "Validation failed", "line": None, "column": None}]

            self.error_panel.set_errors(errors)
            if errors and errors[0].get("line"):
                self.editor.set_error_line(errors[0]["line"])
            self._set_status_error(errors)
            return False

    def _set_status_ok(self):
        self.status_lbl.setText("Synced")
        self.status_lbl.setToolTip("YAML matches backend state and is completely valid.")
        self.status_lbl.setStyleSheet(f"color: {COLOR_HIGHLIGHT}; font-size: 11px; font-weight: 500;")
        self.parseStatusChanged.emit(True, 0)

    def _set_status_error(self, errors: list[dict]):
        count = len(errors)
        err_word = "error" if count == 1 else "errors"
        first_prob = errors[0].get("problem", "Validation error") if errors else "Error"
        first_line = errors[0].get("line") if errors else None
        loc_str = f"Line {first_line}: " if first_line else ""

        self.status_lbl.setText(f"{count} {err_word} - {loc_str}{first_prob}")
        self.status_lbl.setToolTip(f"{count} {err_word} found. Click here to toggle the Problems panel.")
        self.status_lbl.setStyleSheet(f"color: {COLOR_WARNING}; font-size: 11px; font-weight: 600;")
        self.parseStatusChanged.emit(False, count)
