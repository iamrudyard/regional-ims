from __future__ import annotations

# Modern, flat palette shared across the desktop UI.
PALETTE = {
    "background": "#eef2f8",
    "surface": "#ffffff",
    "surface_alt": "#f5f8fd",
    "border": "#d4dced",
    "primary": "#2563eb",
    "primary_hover": "#1d4ed8",
    "primary_pressed": "#1e40af",
    "danger": "#dc2626",
    "danger_hover": "#b91c1c",
    "text": "#1f2937",
    "muted": "#6b7280",
    "header_bg": "#1e293b",
    "header_text": "#f8fafc",
    "row_even": "#ffffff",
    "row_odd": "#f5f8fd",
    "selection": "#dbeafe",
}

FONT_FAMILY = "Segoe UI"


def build_stylesheet() -> str:
    p = PALETTE
    return f"""
    QWidget {{
        background-color: {p['background']};
        color: {p['text']};
        font-family: "{FONT_FAMILY}";
        font-size: 13px;
    }}

    QFrame#Card, QGroupBox {{
        background-color: {p['surface']};
        border: 1px solid {p['border']};
        border-radius: 10px;
    }}

    QGroupBox {{
        margin-top: 14px;
        padding: 12px;
        font-weight: 600;
    }}
    QGroupBox::title {{
        subcontrol-origin: margin;
        subcontrol-position: top left;
        left: 12px;
        padding: 0 4px;
        color: {p['muted']};
    }}

    QLabel#Header {{ font-size: 22px; font-weight: 700; }}
    QLabel#SubHeader {{ font-size: 13px; color: {p['muted']}; }}
    QLabel#Section {{ font-size: 15px; font-weight: 600; }}
    QLabel#Muted {{ color: {p['muted']}; }}
    QLabel#StatValue {{ font-size: 26px; font-weight: 700; color: {p['primary']}; }}

    QLineEdit, QComboBox, QDateEdit, QSpinBox, QDoubleSpinBox, QPlainTextEdit, QTextEdit {{
        background-color: {p['surface']};
        border: 1px solid {p['border']};
        border-radius: 6px;
        padding: 6px 8px;
        selection-background-color: {p['primary']};
        selection-color: #ffffff;
    }}
    QLineEdit:focus, QComboBox:focus, QDateEdit:focus,
    QSpinBox:focus, QDoubleSpinBox:focus, QPlainTextEdit:focus {{
        border: 1px solid {p['primary']};
    }}
    QComboBox::drop-down {{ border: none; width: 22px; }}
    QComboBox QAbstractItemView {{
        background: {p['surface']};
        border: 1px solid {p['border']};
        selection-background-color: {p['selection']};
        selection-color: {p['text']};
        outline: none;
    }}

    QPushButton {{
        background-color: {p['surface']};
        border: 1px solid {p['border']};
        border-radius: 6px;
        padding: 7px 14px;
    }}
    QPushButton:hover {{ background-color: {p['surface_alt']}; }}
    QPushButton:disabled {{ color: {p['muted']}; }}

    QPushButton#Primary {{
        background-color: {p['primary']};
        color: #ffffff;
        border: none;
        font-weight: 600;
    }}
    QPushButton#Primary:hover {{ background-color: {p['primary_hover']}; }}
    QPushButton#Primary:pressed {{ background-color: {p['primary_pressed']}; }}

    QPushButton#Danger {{
        background-color: {p['danger']};
        color: #ffffff;
        border: none;
        font-weight: 600;
    }}
    QPushButton#Danger:hover {{ background-color: {p['danger_hover']}; }}

    QTabWidget::pane {{
        border: 1px solid {p['border']};
        border-radius: 8px;
        background: {p['surface']};
        top: -1px;
    }}
    QTabBar::tab {{
        background: transparent;
        padding: 9px 18px;
        margin-right: 2px;
        border: 1px solid transparent;
        border-top-left-radius: 8px;
        border-top-right-radius: 8px;
        color: {p['muted']};
        font-weight: 600;
    }}
    QTabBar::tab:selected {{
        background: {p['surface']};
        color: {p['primary']};
        border: 1px solid {p['border']};
        border-bottom-color: {p['surface']};
    }}
    QTabBar::tab:hover:!selected {{ color: {p['text']}; }}
    QTabBar::tab:disabled {{
        color: {p['border']};
        padding: 9px 2px;
        margin: 0 1px;
        font-weight: 400;
    }}

    QTableView, QTreeView {{
        background-color: {p['surface']};
        alternate-background-color: {p['row_odd']};
        border: 1px solid {p['border']};
        border-radius: 8px;
        gridline-color: {p['border']};
        selection-background-color: {p['selection']};
        selection-color: {p['text']};
    }}
    QHeaderView::section {{
        background-color: {p['header_bg']};
        color: {p['header_text']};
        padding: 8px;
        border: none;
        font-weight: 600;
    }}
    QTableView::item, QTreeView::item {{ padding: 4px; }}

    QMenuBar {{ background: {p['surface']}; }}
    QMenuBar::item:selected {{ background: {p['selection']}; }}
    QMenu {{ background: {p['surface']}; border: 1px solid {p['border']}; }}
    QMenu::item:selected {{ background: {p['selection']}; }}

    QStatusBar {{ background: {p['header_bg']}; color: {p['header_text']}; }}
    QStatusBar QLabel {{ background: transparent; color: {p['header_text']}; }}
    """
