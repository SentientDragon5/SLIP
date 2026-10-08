"""
SLIP UI Theme: Modern Dark Grey with Subtle Borders.
"""

COLOR_BG_DARK = "#121316"
COLOR_BG_PANEL = "#1A1B20"
COLOR_BG_ELEVATED = "#22242B"
COLOR_BORDER = "#2B2E37"
COLOR_HIGHLIGHT = "#00E599"
COLOR_TEXT_PRIMARY = "#EDEFF4"
COLOR_TEXT_SECONDARY = "#8E95A5"

SLIP_DARK_THEME_QSS = f"""
* {{
    font-family: "Segoe UI", -apple-system, sans-serif;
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
    background-color: #323644;
    color: #FFFFFF;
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
    font-size: 11px;
    color: {COLOR_TEXT_SECONDARY};
}}

QDockWidget::close-button, QDockWidget::float-button {{
    width: 0px;
    height: 0px;
    margin: 0px;
    padding: 0px;
    border: none;
    background: transparent;
}}

QDockWidget::title {{
    background-color: {COLOR_BG_ELEVATED};
    border: 1px solid {COLOR_BORDER};
    border-top-left-radius: 4px;
    border-top-right-radius: 4px;
    padding: 6px 10px;
    color: {COLOR_TEXT_PRIMARY};
    text-align: left;
    margin: 2px 2px 0px 2px;
}}

QDockWidget > QWidget {{
    background-color: {COLOR_BG_PANEL};
    border: 1px solid {COLOR_BORDER};
    border-top: none;
    border-bottom-left-radius: 4px;
    border-bottom-right-radius: 4px;
    margin: 0px 2px 2px 2px;
}}

/* Tabbed Docks */
QTabWidget::pane {{
    border: 1px solid {COLOR_BORDER};
    background-color: {COLOR_BG_PANEL};
    border-radius: 4px;
    margin: 0px 2px 2px 2px;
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
    padding: 6px 14px;
    margin-right: 2px;
}}

QTabBar::tab:selected {{
    color: {COLOR_HIGHLIGHT};
    background-color: {COLOR_BG_PANEL};
    border-bottom: 1px solid {COLOR_BG_PANEL};
}}

/* Dock Separator Resizers */
QMainWindow::separator {{
    background-color: {COLOR_BG_DARK};
    width: 4px;
    height: 4px;
}}
"""


def apply_theme(app):
    app.setStyleSheet(SLIP_DARK_THEME_QSS)
