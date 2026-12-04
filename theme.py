"""Colours, fonts and ttk styles. The colours come from the ST itself: case, paper, desktop and fire button."""

import sys
from tkinter import font as tkfont
from tkinter import ttk


CASE = "#cbc8c0"  # window background
PAPER = "#ffffff"  # lists and fields
INK = "#000000"  # text and borders
GREEN = "#1e7a44"  # selection and keyboard focus
RED = "#d32f1e"  # the Start disk button only
RED_ACTIVE = "#b32717"
MUTED = "#5b5a57"  # disks that are not in the collection, and hints
KEY = "#e4e2dc"  # ordinary buttons

BASE_SIZE = 13 if sys.platform == "darwin" else 11


def fonts(root):
    """Return the named fonts used by the app, built from the system's own UI and fixed-width families."""
    family = tkfont.nametofont("TkDefaultFont", root=root).actual("family")
    fixed = tkfont.nametofont("TkFixedFont", root=root).actual("family")
    return {
        "body": tkfont.Font(root=root, family=family, size=BASE_SIZE),
        "strong": tkfont.Font(root=root, family=family, size=BASE_SIZE, weight="bold"),
        "title": tkfont.Font(root=root, family=fixed, size=BASE_SIZE + 6, weight="bold"),
    }


def apply(root, app_fonts):
    """Style the ttk widgets of `root` and all its dialogs."""
    # The native macOS theme follows system dark mode; clam has fixed light colours.
    style = ttk.Style(root)
    style.theme_use("clam")
    body, strong = app_fonts["body"], app_fonts["strong"]
    style.configure(".", font=body, background=CASE, foreground=INK)
    style.configure("TEntry", fieldbackground=PAPER, foreground=INK)
    style.map("TEntry", bordercolor=[("focus", GREEN)])
    style.configure("Search.TEntry", padding=6)
    for name in ("TRadiobutton", "TCheckbutton"):
        style.map(name, background=[("active", CASE)], foreground=[("disabled", MUTED)])
    style.configure("TButton", background=KEY, bordercolor=INK, padding=(8, 2))
    style.map("TButton", background=[("active", PAPER)], bordercolor=[("focus", GREEN)])
    style.configure("TMenubutton", background=KEY, bordercolor=INK, padding=(8, 2), arrowcolor=INK)
    style.map("TMenubutton", background=[("active", PAPER)], bordercolor=[("focus", GREEN)])
    style.configure("Start.TButton", background=RED, foreground=PAPER, font=strong, padding=(10, 9))
    style.map(
        "Start.TButton",
        background=[("disabled", KEY), ("pressed", RED_ACTIVE), ("active", RED_ACTIVE)],
        foreground=[("disabled", MUTED)],
        bordercolor=[("focus", INK)],
    )
    # The row height follows the font, so rows are not clipped on high-DPI screens.
    style.configure(
        "Treeview", font=body, rowheight=body.metrics("linespace") + 8, background=PAPER,
        fieldbackground=PAPER, foreground=INK, borderwidth=0,
    )
    style.map("Treeview", background=[("selected", GREEN)], foreground=[("selected", PAPER)])
    style.configure("Treeview.Heading", font=strong, background=PAPER, padding=(6, 4), relief="flat")
    style.map("Treeview.Heading", background=[("active", PAPER)])
