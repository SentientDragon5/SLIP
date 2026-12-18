"""
SLIP UI Theme: Professional Studio Dark Theme.
Inspired by VS Code, Blender, and Godot 4:
- Neutral dark slate background hierarchy for low eye fatigue during extended editing sessions
- Subtle, refined Studio Blue (#4C8BF5) accent replacing aggressive neon mint
- Centralized component stylesheets and syntax palettes
"""

from PySide6.QtGui import QPalette, QColor

# -----------------------------------------------------------------------------
# Color Palette Tokens
# -----------------------------------------------------------------------------

COLOR_BG_DARK = "#141518"          # Deepest canvas / background
COLOR_BG_PANEL = "#1A1B21"         # Dock panes, tool panels, sidebars
COLOR_BG_ELEVATED = "#23252F"      # Buttons, cards, active tabs, menus
COLOR_BG_INPUT = "#16171D"         # Spinboxes, line edits, code editor background
COLOR_BG_HOVER = "#292C38"         # Item hover state

COLOR_BORDER = "#2A2D37"           # Subtle structural borders
COLOR_BORDER_LIGHT = "#383C4A"     # Secondary borders / dividers
COLOR_BORDER_FOCUS = "#4C8BF5"     # Active focus ring

# Studio Accent (VS Code / Godot / Blender blue palette)
COLOR_HIGHLIGHT = "#4C8BF5"        # Primary studio blue accent
COLOR_HIGHLIGHT_HOVER = "#5E98F8"  # Slightly brighter on hover
COLOR_HIGHLIGHT_MUTED = "#222D40"  # Subtle blue tint for active tab/selection backgrounds
COLOR_SELECTION = "#263B59"        # Soft blue-slate selection background
COLOR_VALUE_FILL = "#4772B3"       # Filled portion of slider / value bars

# Status & Diagnostic Colors
COLOR_SUCCESS = "#4EAA79"          # Soft muted green for valid states
COLOR_WARNING = "#E56872"          # Soft coral red for errors / warnings
COLOR_WARNING_BG = "#2B1A20"       # Background for error badges / panels
COLOR_WARNING_BORDER = "#5C2630"   # Border for error badges
COLOR_INFO = "#E5C07B"             # Warm amber for unapplied / modified states
COLOR_CAUTION = "#E5A640"          # Orange for cautions (lossy format, override notes)

# Typography Tokens
COLOR_TEXT_PRIMARY = "#E4E7EE"     # High-contrast readable off-white
COLOR_TEXT_SECONDARY = "#8E94A5"   # Muted slate for secondary labels
COLOR_TEXT_MUTED = "#585D6E"       # Subtle hint text / disabled state
COLOR_TEXT_INVERSE = "#FFFFFF"     # Text on dark accent badges / selected rows

# Localized surfaces that are not part of the main panel hierarchy
COLOR_SELECTION_ALT = "#1E293B"    # Active output card background
COLOR_ACCENT_HOVER = "#2F4A70"     # Fake-user shield hover background
COLOR_THUMB_BG = "#121316"         # Inspector thumbnail backdrop
COLOR_CHECKER_A = "#1D1F26"        # Thumbnail transparency checkerboard
COLOR_CHECKER_B = "#242630"

# Syntax Highlighter Palette
SYNTAX_PALETTE = {
    "key": "#5B96F7",              # Calm studio blue for YAML keys
    "bullet": "#E5C07B",           # Warm amber for list bullets (-)
    "number": "#D19A66",           # Warm peach for numeric values
    "boolean": "#C678DD",          # Soft violet for true / false / null
    "string": "#98C379",           # Olive green for string literals
    "comment": "#5C6370",          # Muted slate for comments
}

# -----------------------------------------------------------------------------
# Centralized Reusable Component Styles
# -----------------------------------------------------------------------------

BUTTON_STYLE = f"""
QPushButton {{
    background-color: {COLOR_BG_ELEVATED};
    border: 1px solid {COLOR_BORDER};
    border-radius: 3px;
    padding: 3px 10px;
    font-size: 8.5pt;
    font-weight: 500;
    color: {COLOR_TEXT_PRIMARY};
}}
QPushButton:hover {{
    background-color: {COLOR_BG_HOVER};
    border-color: {COLOR_BORDER_LIGHT};
    color: #FFFFFF;
}}
QPushButton:pressed {{
    background-color: {COLOR_BG_INPUT};
}}
QPushButton:disabled {{
    background-color: {COLOR_BG_PANEL};
    color: {COLOR_TEXT_MUTED};
    border-color: {COLOR_BORDER};
}}
"""

BUTTON_PRIMARY_STYLE = f"""
QPushButton {{
    background-color: {COLOR_BG_ELEVATED};
    border: 1px solid {COLOR_BORDER};
    border-radius: 3px;
    padding: 3px 12px;
    font-size: 8.5pt;
    font-weight: 600;
    color: {COLOR_TEXT_PRIMARY};
}}
QPushButton:hover {{
    background-color: {COLOR_BG_HOVER};
    border-color: {COLOR_BORDER_LIGHT};
    color: #FFFFFF;
}}
QPushButton:pressed {{
    background-color: {COLOR_BG_INPUT};
}}
QPushButton:disabled {{
    background-color: {COLOR_BG_PANEL};
    color: {COLOR_TEXT_MUTED};
    border-color: {COLOR_BORDER};
}}
"""

ICON_BUTTON_STYLE = f"""
QPushButton {{
    background: transparent;
    border: none;
    border-radius: 3px;
    padding: 2px;
}}
QPushButton:hover {{
    background-color: {COLOR_BG_HOVER};
}}
QPushButton:pressed {{
    background-color: {COLOR_BG_INPUT};
}}
"""

INSPECTOR_HEADER_STYLE = f"""
color: {COLOR_TEXT_PRIMARY};
font-weight: 700;
font-size: 11px;
padding: 6px 0 2px 0;
border-bottom: 1px solid {COLOR_BORDER};
"""

STATUS_BAR_STYLE = f"""
QWidget#SlipStatusBar {{
    background-color: {COLOR_BG_DARK};
    border-top: 1px solid {COLOR_BORDER};
}}
"""

TREE_VIEW_STYLE = f"""
QTreeWidget {{
    background-color: {COLOR_BG_PANEL};
    border: 1px solid {COLOR_BORDER};
    border-radius: 4px;
    outline: none;
    padding: 2px;
}}
QTreeWidget::item {{
    height: 28px;
    border-radius: 3px;
    margin: 1px 2px;
    padding: 0px 4px;
}}
QTreeWidget::item:hover {{
    background-color: transparent;
}}
QTreeWidget::item:selected {{
    background-color: transparent;
    border: none;
}}
QTreeWidget::branch {{
    background: transparent;
}}
"""

PROGRESS_BAR_STYLE = f"""
QProgressBar {{
    background-color: {COLOR_BG_INPUT};
    border: 1px solid {COLOR_BORDER};
    border-radius: 4px;
}}
QProgressBar::chunk {{
    background-color: {COLOR_HIGHLIGHT};
    border-radius: 3px;
}}
"""

PARSE_WARNING_BUTTON_STYLE = f"""
QPushButton {{
    background-color: {COLOR_WARNING_BG};
    border: 1px solid {COLOR_WARNING_BORDER};
    border-radius: 3px;
    padding: 2px 8px;
    font-size: 11px;
    font-weight: 700;
    color: {COLOR_WARNING};
}}
QPushButton:hover {{
    background-color: #381E27;
    border-color: {COLOR_WARNING};
}}
"""

CODE_EDITOR_STYLE = f"""
QPlainTextEdit {{
    background-color: {COLOR_BG_INPUT};
    color: {COLOR_TEXT_PRIMARY};
    border: 1px solid {COLOR_BORDER};
    border-radius: 4px;
    selection-background-color: {COLOR_SELECTION};
    selection-color: #FFFFFF;
}}
QPlainTextEdit:focus {{
    border-color: {COLOR_BORDER_FOCUS};
}}
"""

ERROR_PANEL_STYLE = f"""
QFrame#ErrorPanel {{
    background-color: {COLOR_BG_DARK};
    border: 1px solid {COLOR_WARNING_BORDER};
    border-radius: 4px;
}}
"""

ERROR_LIST_STYLE = f"""
QListWidget {{
    background-color: {COLOR_BG_PANEL};
    border: 1px solid {COLOR_BORDER};
    border-radius: 3px;
    outline: none;
}}
QListWidget::item {{
    border-bottom: 1px solid {COLOR_BORDER};
    padding: 0px;
}}
QListWidget::item:hover {{
    background-color: {COLOR_BG_HOVER};
}}
QListWidget::item:selected {{
    background-color: {COLOR_WARNING_BG};
}}
"""

ERROR_BADGE_STYLE = f"""
background-color: {COLOR_WARNING_BG};
color: {COLOR_WARNING};
font-size: 10px;
font-weight: 700;
font-family: Consolas, Cascadia Code, monospace;
padding: 2px 7px;
border-radius: 3px;
border: 1px solid {COLOR_WARNING_BORDER};
"""

# -----------------------------------------------------------------------------
# Main Application Stylesheet (QSS)
# -----------------------------------------------------------------------------

SLIP_DARK_THEME_QSS = f"""
* {{
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    font-size: 12px;
    color: {COLOR_TEXT_PRIMARY};
}}

QMainWindow {{
    background-color: {COLOR_BG_DARK};
}}

/* Menu Bar & Menus */
QMenuBar {{
    background-color: {COLOR_BG_DARK};
    border-bottom: 1px solid {COLOR_BORDER};
    padding: 2px 4px;
}}

QMenuBar::item {{
    padding: 4px 10px;
    border-radius: 4px;
}}

QMenuBar::item:selected {{
    background-color: {COLOR_BG_ELEVATED};
    color: #FFFFFF;
}}

QMenu {{
    background-color: {COLOR_BG_PANEL};
    border: 1px solid {COLOR_BORDER};
    border-radius: 6px;
    padding: 4px 0px;
}}

QMenu::item {{
    padding: 5px 32px 5px 12px;
    margin: 1px 4px;
    border-radius: 4px;
    color: {COLOR_TEXT_PRIMARY};
}}

QMenu::item:selected {{
    background-color: {COLOR_SELECTION};
    color: #FFFFFF;
}}

QMenu::item:disabled {{
    color: {COLOR_TEXT_MUTED};
    background-color: transparent;
}}

QMenu::separator {{
    height: 1px;
    background-color: {COLOR_BORDER};
    margin: 4px 6px;
}}

/* Central Workspace */
#CentralWorkspace {{
    background-color: {COLOR_BG_DARK};
    border: 1px solid {COLOR_BORDER};
    border-radius: 4px;
    margin: 2px;
}}

/* Dock Widgets */
QDockWidget {{
    background-color: transparent;
    color: {COLOR_TEXT_SECONDARY};
}}

QDockWidget::title {{
    background-color: {COLOR_BG_PANEL};
    border: 1px solid {COLOR_BORDER};
    border-bottom: none;
    border-top-left-radius: 4px;
    border-top-right-radius: 4px;
    padding: 5px 8px;
    color: {COLOR_TEXT_PRIMARY};
    font-weight: 600;
    text-align: left;
    margin: 0px;
}}

QDockWidget::close-button, QDockWidget::float-button {{
    background: transparent;
    border: none;
    padding: 2px;
    margin: 0px 1px;
    border-radius: 2px;
}}

QDockWidget::close-button:hover, QDockWidget::float-button:hover {{
    background-color: {COLOR_BG_HOVER};
}}

QDockWidget > QWidget {{
    background-color: {COLOR_BG_PANEL};
    border: 1px solid {COLOR_BORDER};
    border-radius: 4px;
    margin: 0px;
}}

/* Group Box & Inspector Controls */
QGroupBox {{
    border: 1px solid {COLOR_BORDER};
    border-radius: 4px;
    margin-top: 14px;
    padding-top: 12px;
    font-weight: 600;
    color: {COLOR_TEXT_SECONDARY};
}}

QGroupBox::title {{
    subcontrol-origin: margin;
    subcontrol-position: top left;
    padding: 0 4px;
    left: 8px;
    color: {COLOR_HIGHLIGHT};
}}

QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
    background-color: {COLOR_BG_INPUT};
    border: 1px solid {COLOR_BORDER};
    border-radius: 3px;
    padding: 4px 6px;
    color: {COLOR_TEXT_PRIMARY};
}}

QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {{
    border: 1px solid {COLOR_BORDER_FOCUS};
}}

QSpinBox::up-button, QSpinBox::down-button,
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{
    width: 0px;
    height: 0px;
    border: none;
    background: transparent;
}}

QPushButton {{
    background-color: {COLOR_BG_ELEVATED};
    border: 1px solid {COLOR_BORDER};
    border-radius: 3px;
    padding: 4px 10px;
    color: {COLOR_TEXT_PRIMARY};
}}

QPushButton:hover {{
    background-color: {COLOR_BG_HOVER};
    border-color: {COLOR_BORDER_LIGHT};
}}

QPushButton:pressed {{
    background-color: {COLOR_BG_INPUT};
}}

QSlider::groove:horizontal {{
    height: 4px;
    background: {COLOR_BORDER};
    border-radius: 2px;
}}

QSlider::sub-page:horizontal {{
    background: {COLOR_HIGHLIGHT};
    border-radius: 2px;
}}

QSlider::handle:horizontal {{
    background: #FFFFFF;
    border: 1px solid {COLOR_HIGHLIGHT};
    width: 10px;
    margin: -4px 0;
    border-radius: 5px;
}}

QCheckBox {{
    spacing: 6px;
    color: {COLOR_TEXT_PRIMARY};
}}

QCheckBox::indicator {{
    width: 13px;
    height: 13px;
    background-color: {COLOR_BG_INPUT};
    border: 1px solid {COLOR_BORDER};
    border-radius: 3px;
}}

QCheckBox::indicator:hover {{
    border-color: {COLOR_BORDER_LIGHT};
}}

QCheckBox::indicator:checked {{
    background-color: {COLOR_HIGHLIGHT};
    border-color: {COLOR_HIGHLIGHT};
}}

/* Tabbed Docks */
QTabWidget::pane {{
    border: 1px solid {COLOR_BORDER};
    background-color: {COLOR_BG_PANEL};
    border-radius: 4px;
    margin: 0px;
    top: -1px;
}}

QTabBar {{
    background: transparent;
    qproperty-drawBase: 0;
    margin-left: 2px;
}}

QTabBar::tab {{
    background-color: {COLOR_BG_ELEVATED};
    color: {COLOR_TEXT_SECONDARY};
    border: 1px solid {COLOR_BORDER};
    border-bottom: none;
    border-top-left-radius: 4px;
    border-top-right-radius: 4px;
    padding: 5px 12px;
    margin-right: 2px;
}}

QTabBar::tab:selected {{
    color: {COLOR_TEXT_PRIMARY};
    background-color: {COLOR_BG_PANEL};
    border-bottom: 1px solid {COLOR_BG_PANEL};
    border-top: 2px solid {COLOR_HIGHLIGHT};
}}

/* Scrollbars */
QScrollBar:vertical {{
    background-color: transparent;
    width: 6px;
    margin: 0px;
}}

QScrollBar::handle:vertical {{
    background-color: {COLOR_BORDER};
    min-height: 20px;
    border-radius: 3px;
}}

QScrollBar::handle:vertical:hover {{
    background-color: {COLOR_BORDER_LIGHT};
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
    border: none;
    background: transparent;
}}

QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: transparent;
}}

QScrollArea, QAbstractScrollArea {{
    background-color: transparent;
    border: none;
}}

QScrollArea > QWidget > QWidget {{
    background-color: transparent;
}}

QMainWindow::separator {{
    background-color: {COLOR_BG_DARK};
    width: 4px;
    height: 4px;
}}
"""


def apply_theme(app):
    """Apply centralized SLIP Studio Dark Theme to the QApplication."""
    font = app.font()
    font.setFamily("Segoe UI")
    font.setPointSize(9)
    app.setFont(font)

    palette = QPalette()
    palette.setColor(QPalette.Window, QColor(COLOR_BG_PANEL))
    palette.setColor(QPalette.WindowText, QColor(COLOR_TEXT_PRIMARY))
    palette.setColor(QPalette.Base, QColor(COLOR_BG_INPUT))
    palette.setColor(QPalette.AlternateBase, QColor(COLOR_BG_ELEVATED))
    palette.setColor(QPalette.Text, QColor(COLOR_TEXT_PRIMARY))
    palette.setColor(QPalette.Button, QColor(COLOR_BG_ELEVATED))
    palette.setColor(QPalette.ButtonText, QColor(COLOR_TEXT_PRIMARY))
    palette.setColor(QPalette.Highlight, QColor(COLOR_HIGHLIGHT))
    palette.setColor(QPalette.HighlightedText, QColor("#FFFFFF"))
    app.setPalette(palette)

    app.setStyleSheet(SLIP_DARK_THEME_QSS)
