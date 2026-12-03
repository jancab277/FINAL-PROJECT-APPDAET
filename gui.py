"""gui.py - Tkinter interface for the Taylor Series Mathematical Explorer

Collects the function, x and number of terms, calls controller.run_calculation(),
displays the results/series/table/graph, and supports exporting a full PDF report,
TXT/CSV reports, or standalone PNG graph images.
"""

import csv
import os
import textwrap
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import matplotlib.pyplot as plt
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
from matplotlib.backends.backend_pdf import PdfPages

import plotting
from plotting import draw_comparison, draw_partial_curves, export_figure

import tkinter.font as tkfont

# ---------------------------------------------------------------------------
# Imports from the group's files, with TEMP fallbacks so this file runs alone.
# ---------------------------------------------------------------------------
DEFAULT_FUNCTIONS = {
    "exp":  {"label": "e^x",      "x_min": -2.0, "x_max": 2.0, "max_terms": 12},
    "ln":   {"label": "ln(x)",    "x_min": 0.5,  "x_max": 1.5, "max_terms": 20},
    "sin":  {"label": "sin(x)",   "x_min": -2.0, "x_max": 2.0, "max_terms": 12},
    "cos":  {"label": "cos(x)",   "x_min": -2.0, "x_max": 2.0, "max_terms": 12},
    "tan":  {"label": "tan(x)",   "x_min": -1.0, "x_max": 1.0, "max_terms": 5},
    "sinc": {"label": "sin(x)/x", "x_min": -6.0, "x_max": 6.0, "max_terms": 12},
}

# ---------------------------------------------------------------------------
# Themes (colors + fonts) - edit these to re-skin the whole app
# ---------------------------------------------------------------------------
FONT = "Arial"          # available on both Windows and macOS
MONO = "Courier New"    # available on both Windows and macOS

THEMES = {
    "light": {
        "BG": "#f4f6fb",  "CARD": "#ffffff", "HEADER": "#1f3a8a",
        "HEADER_SUB": "#c7d2fe", "ACCENT": "#2563eb", "ACCENT_HV": "#1d4ed8",
        "TEXT": "#1f2937", "MUTED": "#6b7280", "BORDER": "#d9dfee",
        "STRIPE": "#f3f6fc", "SELECT": "#dbe6ff", "HEADING": "#1f3a8a",
        "ERROR_BG": "#fee2e2", "ERROR_FG": "#b91c1c",
    },
    "dark": {
        "BG": "#0f172a",  "CARD": "#1e293b", "HEADER": "#172554",
        "HEADER_SUB": "#93c5fd", "ACCENT": "#3b82f6", "ACCENT_HV": "#2563eb",
        "TEXT": "#e5e7eb", "MUTED": "#94a3b8", "BORDER": "#334155",
        "STRIPE": "#253349", "SELECT": "#334155", "HEADING": "#1e3a8a",
        "ERROR_BG": "#7f1d1d", "ERROR_FG": "#fecaca",
    },
}

APP_TITLE = "Taylor Series Mathematical Explorer"
APP_DESC = (
    "Approximate e^x, ln(x), sin(x), cos(x), tan(x) and sin(x)/x using Taylor series. "
    "Pick a function, enter x and the number of terms, then compare the estimate "
    "with the real value through a term-by-term table and a graph."
)

ZOOM_FACTOR = 0.85   # smaller = faster zoom per scroll step (0.85 = 15% per step)

try:
    from config import FUNCTIONS as _CFG_FUNCTIONS
    FUNCTIONS = dict(_CFG_FUNCTIONS)
    if "sinc" not in FUNCTIONS and "sin(x)/x" not in FUNCTIONS:
        FUNCTIONS["sinc"] = DEFAULT_FUNCTIONS["sinc"]
except ImportError:
    FUNCTIONS = dict(DEFAULT_FUNCTIONS)


def _fallback_run_calculation(func, x_text, n_text):
    """Fallback calculation used when controller.py is missing or lacks a new function."""
    cfg = FUNCTIONS[func]
    try:
        x = float(x_text)
    except ValueError:
        raise ValueError("x must be a number.")

    if func == "ln" and x <= 0:
        raise ValueError("For ln(x), 'x' must be greater than 0.")

    try:
        n = int(n_text)
    except ValueError:
        raise ValueError("Number of terms must be a whole number.")
    max_terms = cfg.get("max_terms", 20)
    if not 1 <= n <= max_terms:
        raise ValueError(f"Number of terms must be between 1 and {max_terms}.")

    sums = [plotting._approximate(func, x, k) for k in range(1, n + 1)]
    terms = [sums[0]] + [sums[i] - sums[i - 1] for i in range(1, n)]
    reference = plotting._real_value(func, x)

    formulas = [""] * n
    general = ""
    if func in ("sinc", "sin(x)/x"):
        general = "sin(x)/x = sum_{k=0}^{n-1} (-1)^k * x^(2k) / (2k+1)!"
        formulas = [
            f"{'(-1)^' + str(k) + ' * ' if k > 0 else ''}x^{2*k} / {2*k + 1}!"
            for k in range(n)
        ]

    return {
        "x": x, "n": n, "approx": sums[-1], "reference": reference,
        "error": abs(sums[-1] - reference), "terms": terms, "sums": sums,
        "formulas": formulas, "general": general, "n_terms_text": "",
        "substituted": "", "evaluated": "",
    }


try:
    from controller import run_calculation as _controller_run

    def run_calculation(func, x_text, n_text):
        try:
            return _controller_run(func, x_text, n_text)
        except ValueError as err:
            if func in ("sinc", "sin(x)/x") and "Unsupported" in str(err):
                return _fallback_run_calculation(func, x_text, n_text)
            raise
except ImportError:
    run_calculation = _fallback_run_calculation


# ---------------------------------------------------------------------------
# The app window
# ---------------------------------------------------------------------------
class TaylorApp:
    def __init__(self, root):
        self.root = root
        root.title(APP_TITLE)
        root.geometry("1200x800")
        root.minsize(1000, 700)

        self.theme_name = "light"
        self.c = THEMES[self.theme_name]

        self.label_to_key = {str(cfg["label"]): key for key, cfg in FUNCTIONS.items()}
        self.func_var = tk.StringVar(value=next(iter(self.label_to_key)))
        self.x_var = tk.StringVar(value="1")
        self.n_var = tk.StringVar(value="3")
        self.partial_var = tk.BooleanVar(value=True)
        self.hint_var = tk.StringVar()
        self.error_var = tk.StringVar()
        self.series_var = tk.StringVar(value="Press Calculate to see the series.")
        self.result_vars = {
            name: tk.StringVar(value="-")
            for name in ("x", "n", "estimate", "real", "error")
        }
        self.last_func = None
        self.last_result = None

        global FONT
        FONT = "Poppins" if "Poppins" in tkfont.families() else "Arial"

        self._setup_style()
        self._build_widgets()
        self.update_limits()

    # ---------------- layout ----------------
    def _build_widgets(self):
        c = self.c

        # ---------- Header banner (title + description) ----------
        self.header = tk.Frame(self.root, bg=c["HEADER"])
        self.header.pack(fill="x")
        self.title_lbl = tk.Label(self.header, text="Σ  " + APP_TITLE, bg=c["HEADER"],
                                  fg="white", font=(FONT, 18, "bold"), anchor="w")
        self.title_lbl.pack(fill="x", padx=20, pady=(14, 2))
        self.desc_lbl = tk.Label(self.header, text=APP_DESC, bg=c["HEADER"],
                                 fg=c["HEADER_SUB"], font=(FONT, 10), anchor="w",
                                 justify="left", wraplength=1100)
        self.desc_lbl.pack(fill="x", padx=20, pady=(0, 14))
        # keep the description wrapped correctly when the window is resized
        self.header.bind("<Configure>",
                         lambda e: self.desc_lbl.configure(wraplength=max(200, e.width - 40)))

        # ---------- Input bar ----------
        top = ttk.Frame(self.root, padding=(16, 12, 16, 4))
        top.pack(fill="x")
        top.columnconfigure(7, weight=1)   # pushes the theme button to the far right

        ttk.Label(top, text="Function").grid(row=0, column=0, sticky="w")
        ttk.Label(top, text="x").grid(row=0, column=1, sticky="w")
        ttk.Label(top, text="Terms").grid(row=0, column=2, sticky="w")

        combo = ttk.Combobox(top, textvariable=self.func_var, state="readonly",
                             values=list(self.label_to_key), width=10)
        combo.grid(row=1, column=0, padx=(0, 12))
        combo.bind("<<ComboboxSelected>>", lambda e: self.update_limits())

        ttk.Entry(top, textvariable=self.x_var, width=8).grid(row=1, column=1, padx=(0, 12))
        ttk.Entry(top, textvariable=self.n_var, width=6).grid(row=1, column=2, padx=(0, 16))

        ttk.Button(top, text="Calculate", style="Accent.TButton",
                   command=self.on_calculate).grid(row=1, column=3, padx=(0, 8))
        ttk.Button(top, text="Export", command=self.on_export).grid(row=1, column=4, padx=(0, 8))
        ttk.Button(top, text="Expand table", command=self.open_full_table).grid(row=1, column=5, padx=(0, 16))
        ttk.Checkbutton(top, text="Show partial sums on graph", variable=self.partial_var,
                        command=self.on_partial_toggle).grid(row=1, column=6)

        self.theme_btn = ttk.Button(top, text="Dark mode", command=self.toggle_theme)
        self.theme_btn.grid(row=1, column=7, sticky="e")

        ttk.Label(top, textvariable=self.hint_var, style="Hint.TLabel").grid(
            row=2, column=0, columnspan=8, sticky="w", pady=(6, 0))

        # Enter key = Calculate
        self.root.bind("<Return>", lambda e: self.on_calculate())

        # ---------- Error bar (red only when there is a message) ----------
        self.error_label = tk.Label(self.root, textvariable=self.error_var,
                                    bg=c["BG"], fg=c["ERROR_FG"], font=(FONT, 10, "bold"),
                                    anchor="w", padx=16, pady=6)
        self.error_label.pack(side="bottom", fill="x")

        # ---------- Body ----------
        body = ttk.Frame(self.root, padding=(16, 8, 16, 0))
        body.pack(fill="both", expand=True)
        left = ttk.Frame(body)
        left.pack(side="left", fill="both", expand=True, padx=(0, 8))
        right = ttk.Frame(body)
        right.pack(side="right", fill="both", expand=True, padx=(8, 0))

        # Results card
        results = ttk.LabelFrame(left, text=" Results ", style="Card.TLabelframe", padding=10)
        results.pack(fill="x", pady=(0, 10))
        results.columnconfigure(1, weight=1)
        rows = [("x", "x"), ("Terms", "n"), ("Estimate", "estimate"),
                ("Real value", "real"), ("Error", "error")]
        for i, (text, key) in enumerate(rows):
            ttk.Label(results, text=text, style="Key.Card.TLabel").grid(
                row=i, column=0, sticky="w", pady=1)
            ttk.Label(results, textvariable=self.result_vars[key],
                      style="Value.Card.TLabel").grid(row=i, column=1, sticky="w", padx=14)

        # Series card (scrollable so long expansions don't push the table off-screen)
        series = ttk.LabelFrame(left, text=" Series ", style="Card.TLabelframe", padding=8)
        series.pack(fill="x", pady=(0, 10))
        self.series_text = tk.Text(
            series, height=6, wrap="word", font=(MONO, 9),
            bg=c["CARD"], fg=c["TEXT"], bd=0, highlightthickness=0,
        )
        series_scroll = ttk.Scrollbar(series, orient="vertical", command=self.series_text.yview)
        self.series_text.configure(yscrollcommand=series_scroll.set)
        self.series_text.insert("1.0", self.series_var.get())
        self.series_text.configure(state="disabled")
        self.series_text.pack(side="left", fill="x", expand=True)
        series_scroll.pack(side="right", fill="y")

        # Term table card
        table = ttk.LabelFrame(left, text=" Term table ", style="Card.TLabelframe", padding=8)
        table.pack(fill="both", expand=True, pady=(0, 10))
        cols = ("k", "formula", "term", "total")
        self.tree = ttk.Treeview(table, columns=cols, show="headings", height=8)
        for col, head, width in (("k", "k", 40), ("formula", "Term formula", 150),
                                 ("term", "Term value", 120), ("total", "Running total", 120)):
            self.tree.heading(col, text=head)
            self.tree.column(col, width=width, anchor="center")
        self.tree.tag_configure("odd", background=c["STRIPE"], foreground=c["TEXT"])
        self.tree.tag_configure("even", background=c["CARD"], foreground=c["TEXT"])
        scroll = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

        # Graph card
        graph_card = ttk.LabelFrame(right, text=" Graph ", style="Card.TLabelframe", padding=6)
        graph_card.pack(fill="both", expand=True, pady=(0, 10))

        # ---- NEW: navigation hint + reset button ----
        graph_head = ttk.Frame(graph_card, style="Card.TFrame")
        graph_head.pack(fill="x")
        ttk.Label(graph_head, text="Scroll = zoom  •  Drag = pan  •  Double-click = reset",
                  style="Key.Card.TLabel").pack(side="left")
        ttk.Button(graph_head, text="Reset view", command=self.reset_view).pack(side="right")
        # ---------------------------------------------

        self.fig = Figure(figsize=(6, 4.5), dpi=100, facecolor=c["CARD"])
        self.ax = self.fig.add_subplot(111)
        self.ax.set_title("Press Calculate to draw the graph")
        self._style_axes()
        self.canvas = FigureCanvasTkAgg(self.fig, master=graph_card)
        self.canvas.get_tk_widget().pack(fill="both", expand=True)

        self.toolbar_frame = ttk.Frame(graph_card, style="Card.TFrame")
        self.toolbar_frame.pack(fill="x")
        self.toolbar = NavigationToolbar2Tk(self.canvas, self.toolbar_frame)
        self.toolbar.update()
        self._style_toolbar()
        self._init_navigation()

    # ---------------- theming ----------------
    def _setup_style(self):
        c = self.c
        self.root.configure(bg=c["BG"])
        s = ttk.Style()
        s.theme_use("clam")   # the most customizable built-in theme

        s.configure(".", background=c["BG"], foreground=c["TEXT"], font=(FONT, 10))
        s.configure("TFrame", background=c["BG"])
        s.configure("Card.TFrame", background=c["CARD"])
        s.configure("TLabel", background=c["BG"], foreground=c["TEXT"])
        s.configure("Hint.TLabel", foreground=c["MUTED"], font=(FONT, 9, "italic"))

        # Cards
        s.configure("Card.TLabelframe", background=c["CARD"], bordercolor=c["BORDER"],
                    lightcolor=c["BORDER"], darkcolor=c["BORDER"],
                    relief="solid", borderwidth=1)
        s.configure("Card.TLabelframe.Label", background=c["CARD"],
                    foreground=c["ACCENT"], font=(FONT, 10, "bold"))
        s.configure("Card.TLabel", background=c["CARD"], foreground=c["TEXT"])
        s.configure("Key.Card.TLabel", background=c["CARD"], foreground=c["MUTED"])
        s.configure("Value.Card.TLabel", background=c["CARD"], foreground=c["TEXT"],
                    font=(MONO, 10, "bold"))

        # Inputs
        s.configure("TEntry", fieldbackground=c["CARD"], foreground=c["TEXT"],
                    insertcolor=c["TEXT"], bordercolor=c["BORDER"],
                    lightcolor=c["BORDER"], darkcolor=c["BORDER"], padding=4)
        s.configure("TCombobox", fieldbackground=c["CARD"], foreground=c["TEXT"],
                    background=c["CARD"], arrowcolor=c["TEXT"],
                    bordercolor=c["BORDER"], padding=4)
        s.map("TCombobox",
              fieldbackground=[("readonly", c["CARD"])],
              foreground=[("readonly", c["TEXT"])],
              selectbackground=[("readonly", c["CARD"])],
              selectforeground=[("readonly", c["TEXT"])])
        self.root.option_add("*TCombobox*Listbox.background", c["CARD"])
        self.root.option_add("*TCombobox*Listbox.foreground", c["TEXT"])
        self.root.option_add("*TCombobox*Listbox.selectBackground", c["ACCENT"])
        self.root.option_add("*TCombobox*Listbox.selectForeground", "white")
        s.configure("TCheckbutton", background=c["BG"], foreground=c["TEXT"])
        s.map("TCheckbutton", background=[("active", c["BG"])])

        # Buttons
        s.configure("TButton", padding=(12, 6), background=c["CARD"],
                    foreground=c["TEXT"], bordercolor=c["BORDER"],
                    lightcolor=c["CARD"], darkcolor=c["CARD"], focuscolor=c["CARD"])
        s.map("TButton", background=[("active", c["STRIPE"])])
        s.configure("Accent.TButton", background=c["ACCENT"], foreground="white",
                    font=(FONT, 10, "bold"), borderwidth=0, padding=(16, 7),
                    lightcolor=c["ACCENT"], darkcolor=c["ACCENT"])
        s.map("Accent.TButton", background=[("active", c["ACCENT_HV"])])

        # Table
        s.configure("Treeview", background=c["CARD"], fieldbackground=c["CARD"],
                    foreground=c["TEXT"], rowheight=26, bordercolor=c["BORDER"],
                    font=(MONO, 9))
        s.configure("Treeview.Heading", background=c["HEADING"], foreground="white",
                    font=(FONT, 9, "bold"), padding=6, relief="flat")
        s.map("Treeview.Heading", background=[("active", c["ACCENT"])])
        s.map("Treeview", background=[("selected", c["SELECT"])],
              foreground=[("selected", c["TEXT"])])

        # Scrollbar
        s.configure("Vertical.TScrollbar", background=c["BORDER"], troughcolor=c["BG"],
                    bordercolor=c["BG"], arrowcolor=c["TEXT"])

    def _style_axes(self, ax=None):
        """Color the graph (axes, text, legend) to match the current theme."""
        ax = ax or self.ax
        c = self.c
        ax.set_facecolor(c["CARD"])
        ax.title.set_color(c["TEXT"])
        ax.xaxis.label.set_color(c["TEXT"])
        ax.yaxis.label.set_color(c["TEXT"])
        ax.tick_params(colors=c["MUTED"])
        for spine in ax.spines.values():
            spine.set_color(c["BORDER"])
        legend = ax.get_legend()
        if legend:
            legend.get_frame().set_facecolor(c["CARD"])
            legend.get_frame().set_edgecolor(c["BORDER"])
            for text in legend.get_texts():
                text.set_color(c["TEXT"])

    def toggle_theme(self):
        self.theme_name = "dark" if self.theme_name == "light" else "light"
        self.apply_theme()

    def apply_theme(self):
        """Re-color every widget, the table stripes and the graph."""
        self.c = c = THEMES[self.theme_name]
        self._setup_style()
        self._style_toolbar()

        self.header.configure(bg=c["HEADER"])
        self.title_lbl.configure(bg=c["HEADER"], fg="white")
        self.desc_lbl.configure(bg=c["HEADER"], fg=c["HEADER_SUB"])
        self.series_text.configure(bg=c["CARD"], fg=c["TEXT"])
        self.error_label.configure(bg=c["ERROR_BG"] if self.error_var.get() else c["BG"],
                                   fg=c["ERROR_FG"])
        self.tree.tag_configure("odd", background=c["STRIPE"], foreground=c["TEXT"])
        self.tree.tag_configure("even", background=c["CARD"], foreground=c["TEXT"])
        self.theme_btn.configure(text="Light mode" if self.theme_name == "dark" else "Dark mode")

        self.fig.set_facecolor(c["CARD"])
        if self.last_result is not None:
            self._refresh_curves()
        else:
            self._style_axes()
            self.canvas.draw()

    def _style_toolbar(self):
        """Recolor the Matplotlib toolbar (and the x, y readout) to match the theme."""
        c = self.c
        self.toolbar_frame.configure(style="Card.TFrame")

        def paint(widget):
            for opt, val in (("background", c["CARD"]),
                             ("highlightbackground", c["CARD"]),
                             ("activebackground", c["STRIPE"]),
                             ("foreground", c["TEXT"])):
                try:
                    widget.configure(**{opt: val})
                except tk.TclError:
                    pass   # this widget doesn't support that option, skip it
            for child in widget.winfo_children():
                paint(child)

        paint(self.toolbar)

    # ---------------- helpers ----------------
    def _current_func(self):
        return self.label_to_key[self.func_var.get()]

    # ---------------- actions ----------------
    def update_limits(self):
        """Update the hint label when the function changes (no -2 to 2 graph limit)."""
        func = self._current_func()
        cfg = FUNCTIONS[func]
        max_terms = cfg.get("max_terms", 20)
        domain_note = "x > 0 (domain of ln)" if func == "ln" else "any real x"
        self.hint_var.set(f"Domain: {domain_note}; terms from 1 to {max_terms}.")

    def on_calculate(self):
        """Read inputs, call the controller, update the display."""
        func = self._current_func()
        try:
            result = run_calculation(func, self.x_var.get(), self.n_var.get())
        except ValueError as err:
            self.show_error(str(err))
            return

        self.last_func = func
        self.last_result = result
        self.show_error("")
        self.show_results(result)
        self.show_table(result)
        self.show_series(result)
        self.show_plot(func, result)

    def show_results(self, result):
        self.result_vars["x"].set(f"{result['x']}")
        self.result_vars["n"].set(f"{result['n']}")
        self.result_vars["estimate"].set(f"{result['approx']:.10f}")
        self.result_vars["real"].set(f"{result['reference']:.10f}")
        self.result_vars["error"].set(f"{result['error']:.10f}")

    def show_table(self, result):
        self.tree.delete(*self.tree.get_children())
        terms, sums = result["terms"], result["sums"]
        formulas = result.get("formulas") or [""] * len(terms)
        for k, (f, t, s) in enumerate(zip(formulas, terms, sums), start=1):
            tag = "odd" if k % 2 else "even"
            self.tree.insert("", "end", values=(k, f, f"{t:.6f}", f"{s:.6f}"), tags=(tag,))

    def show_series(self, result):
        """Fill the Series panel (general, n-term, substituted, evaluated)."""
        lines = [result.get("general", ""), result.get("n_terms_text", ""),
                 result.get("substituted", ""), result.get("evaluated", "")]
        text = "\n".join(line for line in lines if line) or "(series text not available yet)"
        self.series_var.set(text)
        self.series_text.configure(state="normal")
        self.series_text.delete("1.0", "end")
        self.series_text.insert("1.0", text)
        self.series_text.configure(state="disabled")

    def show_plot(self, func, result):
        """Fresh calculation: draw the default window and remember it as the 'home' view."""
        draw_comparison(self.ax, func, result["n"], result["x"], result["approx"])
        if self.partial_var.get():
            draw_partial_curves(self.ax, func, result["n"], x_value=result["x"])
        self._style_axes()
        self.home_view = (self.ax.get_xlim(), self.ax.get_ylim())
        self._computed_range = self.home_view[0]
        self.toolbar.update()          # clear the toolbar's old zoom history
        self.canvas.draw()

    # ---------------- graph navigation (zoom / pan like Desmos) ----------------
    def _init_navigation(self):
        self.home_view = None          # (xlim, ylim) right after Calculate
        self._computed_range = None    # x-range the curves were calculated for
        self._drag = None
        self._refresh_job = None
        self._refreshing = False
        self.canvas.mpl_connect("scroll_event", self._on_scroll)
        self.canvas.mpl_connect("button_press_event", self._on_press)
        self.canvas.mpl_connect("motion_notify_event", self._on_motion)
        self.canvas.mpl_connect("button_release_event", self._on_release)
        self.canvas.mpl_connect("draw_event", self._on_draw)

    def _on_scroll(self, event):
        """Mouse wheel: zoom in/out around the cursor."""
        if event.inaxes != self.ax or self.last_result is None:
            return
        sign = 1 if event.button == "up" else -1
        amount = max(abs(event.step), 0.25)      # keeps trackpads from being too fast/slow
        factor = ZOOM_FACTOR ** (sign * amount)  # < 1 means zoom in
        x0, x1 = self.ax.get_xlim()
        y0, y1 = self.ax.get_ylim()
        xc, yc = event.xdata, event.ydata
        self.ax.set_xlim(xc - (xc - x0) * factor, xc + (x1 - xc) * factor)
        self.ax.set_ylim(yc - (yc - y0) * factor, yc + (y1 - yc) * factor)
        self.canvas.draw_idle()

    def _on_press(self, event):
        """Left click: start panning. Double-click: reset the view."""
        if event.inaxes != self.ax or self.last_result is None or self.toolbar.mode:
            return                                # toolbar zoom/pan tool is active
        if event.dblclick:
            self.reset_view()
            return
        if event.button == 1:
            self._drag = (event.x, event.y, self.ax.get_xlim(), self.ax.get_ylim())
            self.canvas.get_tk_widget().configure(cursor="fleur")

    def _on_motion(self, event):
        if self._drag is None or event.x is None:
            return
        px, py, (x0, x1), (y0, y1) = self._drag
        box = self.ax.bbox
        dx = (event.x - px) / box.width * (x1 - x0)
        dy = (event.y - py) / box.height * (y1 - y0)
        self.ax.set_xlim(x0 - dx, x1 - dx)
        self.ax.set_ylim(y0 - dy, y1 - dy)
        self.canvas.draw_idle()

    def _on_release(self, event):
        if self._drag is not None:
            self._drag = None
            self.canvas.get_tk_widget().configure(cursor="")

    def _on_draw(self, event):
        """After any view change, recalculate the curves if the view left the calculated range."""
        if self._refreshing or self.last_result is None or self._computed_range is None:
            return
        lo, hi = self._computed_range
        v0, v1 = self.ax.get_xlim()
        if v0 < lo or v1 > hi or (v1 - v0) < 0.2 * (hi - lo):
            if self._refresh_job is not None:
                self.root.after_cancel(self._refresh_job)
            self._refresh_job = self.root.after(120, self._refresh_curves)

    def _refresh_curves(self):
        """Redraw the curves for the visible x-range (plus a margin), keeping the current view."""
        self._refresh_job = None
        if self.last_result is None:
            return
        res, func = self.last_result, self.last_func
        x0, x1 = self.ax.get_xlim()
        y0, y1 = self.ax.get_ylim()
        width = x1 - x0
        lo, hi = x0 - 0.5 * width, x1 + 0.5 * width
        self._refreshing = True
        try:
            draw_comparison(self.ax, func, res["n"], res["x"], res["approx"],
                            x_min=lo, x_max=hi)
            if self.partial_var.get():
                draw_partial_curves(self.ax, func, res["n"], x_min=lo, x_max=hi,
                                    x_value=res["x"])
            self._style_axes()
            self.ax.set_xlim(x0, x1)
            self.ax.set_ylim(y0, y1)
            self._computed_range = (lo, hi)
            self.canvas.draw()
        finally:
            self._refreshing = False

    def reset_view(self):
        """Go back to the view you got right after pressing Calculate."""
        if self.last_result is None or self.home_view is None:
            return
        self.ax.set_xlim(*self.home_view[0])
        self.ax.set_ylim(*self.home_view[1])
        self.canvas.draw_idle()

    def on_partial_toggle(self):
        """Show/hide the partial-sum curves without losing your zoom."""
        if self.last_result is not None:
            self._refresh_curves()

    def open_full_table(self):
        """Open the Term table in a large, resizable full-screen-ready window."""
        if self.last_result is None or self.last_func is None:
            messagebox.showinfo("No Table Data", "Please run Calculate first.")
            return

        c = self.c
        res = self.last_result
        label = FUNCTIONS[self.last_func]["label"]

        win = tk.Toplevel(self.root)
        win.title(f"Full Term Table — {label} (x = {res['x']}, n = {res['n']})")
        win.geometry("950x650")
        win.configure(bg=c["BG"])

        bar = tk.Frame(win, bg=c["HEADER"], padx=16, pady=10)
        bar.pack(fill="x")
        tk.Label(
            bar,
            text=f"{label}  |  x = {res['x']}  |  Terms = {res['n']}  |  Estimate = {res['approx']:.10f}",
            bg=c["HEADER"], fg="white", font=(FONT, 11, "bold"), anchor="w",
        ).pack(side="left")

        frame = ttk.Frame(win, padding=12)
        frame.pack(fill="both", expand=True)

        cols = ("k", "formula", "term", "total")
        tree = ttk.Treeview(frame, columns=cols, show="headings")
        for col, head, width in (
            ("k", "k", 70),
            ("formula", "Term formula", 340),
            ("term", "Term value", 220),
            ("total", "Running total", 220),
        ):
            tree.heading(col, text=head)
            tree.column(col, width=width, anchor="center")

        tree.tag_configure("odd", background=c["STRIPE"], foreground=c["TEXT"])
        tree.tag_configure("even", background=c["CARD"], foreground=c["TEXT"])

        formulas = res.get("formulas") or [""] * len(res["terms"])
        for k, (f, t, s) in enumerate(zip(formulas, res["terms"], res["sums"]), start=1):
            tag = "odd" if k % 2 else "even"
            tree.insert("", "end", values=(k, f, f"{t:.10f}", f"{s:.10f}"), tags=(tag,))

        scroll = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

    def _export_pdf_report(self, filepath):
        """Generate a clean, multi-page PDF report supporting up to 50+ terms without clipping."""
        res = self.last_result
        func = self.last_func
        label = FUNCTIONS[func]["label"]

        formulas = res.get("formulas") or [""] * len(res["terms"])
        all_rows = [
            [str(k), fm, f"{tm:.6f}", f"{sm:.6f}"]
            for k, (fm, tm, sm) in enumerate(zip(formulas, res["terms"], res["sums"]), start=1)
        ]

        # Split table into chunks of 32 rows per page so 50 terms never clip
        rows_per_page = 32
        table_chunks = [
            all_rows[i:i + rows_per_page]
            for i in range(0, max(1, len(all_rows)), rows_per_page)
        ]
        total_pages = 2 + len(table_chunks)

        def _add_page_header(fig, subtitle, page_num):
            fig.text(
                0.5, 0.965,
                "Taylor Series Mathematical Explorer — Complete Report",
                ha="center", va="top", fontsize=14, fontweight="bold",
            )
            fig.text(
                0.5, 0.940,
                f"Function: {label}   |   x = {res['x']}   |   Terms (n) = {res['n']}   |   {subtitle}",
                ha="center", va="top", fontsize=9.5, color="#333333",
            )
            fig.text(
                0.5, 0.02,
                f"Page {page_num} of {total_pages}",
                ha="center", va="bottom", fontsize=8.5, color="#666666",
            )

        with PdfPages(filepath) as pdf:
            # ---------------------------------------------------------------
            # PAGE 1: Results Summary + Large Comparison Graph
            # ---------------------------------------------------------------
            fig1 = Figure(figsize=(8.5, 11.0), dpi=150)
            _add_page_header(fig1, "Results & Visual Comparison", 1)

            results_text = (
                "RESULTS SUMMARY\n"
                "──────────────────────────────────────────\n"
                f"Function   : {label}\n"
                f"x          : {res['x']}\n"
                f"Terms (n)  : {res['n']}\n"
                f"Estimate   : {res['approx']:.10f}\n"
                f"Real value : {res['reference']:.10f}\n"
                f"Error      : {res['error']:.10f}"
            )
            fig1.text(
                0.08, 0.895, results_text,
                ha="left", va="top", fontsize=9.5, family="monospace",
                bbox=dict(boxstyle="round,pad=0.7", facecolor="#f7f9fc", edgecolor="#cccccc"),
            )

            ax_graph = fig1.add_axes([0.10, 0.14, 0.80, 0.52])
            draw_comparison(ax_graph, func, res["n"], res["x"], res["approx"])
            if self.partial_var.get():
                draw_partial_curves(ax_graph, func, res["n"], x_value=res["x"])
            ax_graph.title.set_fontsize(11)
            ax_graph.xaxis.label.set_fontsize(9.5)
            ax_graph.yaxis.label.set_fontsize(9.5)
            ax_graph.tick_params(labelsize=8.5)

            pdf.savefig(fig1)
            plt.close(fig1)

            # ---------------------------------------------------------------
            # PAGE 2: Complete Series Breakdown (Unclipped)
            # ---------------------------------------------------------------
            fig2 = Figure(figsize=(8.5, 11.0), dpi=150)
            _add_page_header(fig2, "Complete Series Expansion", 2)

            raw_series = self.series_var.get().splitlines()
            wrapped_lines = []
            for line in raw_series:
                wrapped_lines.extend(
                    textwrap.wrap(line, width=86, subsequent_indent="    ") or [""]
                )
                wrapped_lines.append("")  # blank separator between stages

            series_box_text = "SERIES BREAKDOWN\n" + "─" * 86 + "\n" + "\n".join(wrapped_lines).strip()
            fig2.text(
                0.07, 0.895, series_box_text,
                ha="left", va="top", fontsize=8.0, family="monospace",
                bbox=dict(boxstyle="round,pad=0.65", facecolor="#f7f9fc", edgecolor="#cccccc"),
            )

            pdf.savefig(fig2)
            plt.close(fig2)

            # ---------------------------------------------------------------
            # PAGE 3+: Paginated Term-by-Term Table
            # ---------------------------------------------------------------
            for chunk_idx, chunk in enumerate(table_chunks):
                page_num = 3 + chunk_idx
                fig_tbl = Figure(figsize=(8.5, 11.0), dpi=150)
                start_k = chunk[0][0]
                end_k = chunk[-1][0]
                _add_page_header(fig_tbl, f"Term-by-Term Table (Terms {start_k}–{end_k})", page_num)

                ax_table = fig_tbl.add_axes([0.07, 0.06, 0.86, 0.83])
                ax_table.axis("off")

                tbl = ax_table.table(
                    cellText=chunk,
                    colLabels=["k", "Term Formula", "Term Value", "Running Total"],
                    colWidths=[0.08, 0.44, 0.24, 0.24],
                    loc="upper center",
                    cellLoc="center",
                )
                tbl.auto_set_font_size(False)
                tbl.set_fontsize(8.5)
                tbl.scale(1.0, 1.35)

                for col_idx in range(4):
                    header_cell = tbl[(0, col_idx)]
                    header_cell.set_facecolor("#1f3a8a")
                    header_cell.get_text().set_color("white")
                    header_cell.get_text().set_weight("bold")

                # Subtle alternating row stripes matching the app
                for row_idx in range(1, len(chunk) + 1):
                    bg = "#f3f6fc" if row_idx % 2 == 1 else "#ffffff"
                    for col_idx in range(4):
                        tbl[(row_idx, col_idx)].set_facecolor(bg)

                pdf.savefig(fig_tbl)
                plt.close(fig_tbl)

    def on_export(self):
        """Export full report as PDF (default), TXT, CSV, or standalone PNG graph."""
        if self.last_result is None or self.last_func is None:
            messagebox.showinfo("Nothing to Export", "Please run Calculate before exporting.")
            return

        filepath = filedialog.asksaveasfilename(
            title="Export Taylor Series Results",
            defaultextension=".pdf",
            initialfile=f"taylor_{self.last_func}_x{self.last_result['x']}",
            filetypes=[
                ("Full PDF Report (*.pdf)", "*.pdf"),
                ("Text Report (*.txt)", "*.txt"),
                ("CSV Table (*.csv)", "*.csv"),
                ("Graph Image Only (*.png)", "*.png"),
            ],
        )
        if not filepath:
            return

        ext = os.path.splitext(filepath)[1].lower()
        res = self.last_result
        label = FUNCTIONS[self.last_func]["label"]

        try:
            if ext == ".pdf":
                self._export_pdf_report(filepath)
                messagebox.showinfo("Export Complete", f"Full PDF report saved to:\n{filepath}")
            elif ext == ".png":
                export_figure(self.fig, filepath)
                messagebox.showinfo("Export Complete", f"Graph image saved to:\n{filepath}")
            elif ext == ".csv":
                with open(filepath, "w", newline="", encoding="utf-8") as f:
                    writer = csv.writer(f)
                    writer.writerow(["Function", label])
                    writer.writerow(["x", res["x"]])
                    writer.writerow(["Terms (n)", res["n"]])
                    writer.writerow(["Estimate", f"{res['approx']:.10f}"])
                    writer.writerow(["Real Value", f"{res['reference']:.10f}"])
                    writer.writerow(["Absolute Error", f"{res['error']:.10f}"])
                    writer.writerow([])
                    writer.writerow(["k", "Term Formula", "Term Value", "Running Total"])
                    formulas = res.get("formulas") or [""] * len(res["terms"])
                    for k, (fm, tm, sm) in enumerate(zip(formulas, res["terms"], res["sums"]), start=1):
                        writer.writerow([k, fm, f"{tm:.10f}", f"{sm:.10f}"])
                messagebox.showinfo("Export Complete", f"CSV table saved to:\n{filepath}")
            else:
                with open(filepath, "w", encoding="utf-8") as f:
                    f.write("TAYLOR SERIES MATHEMATICAL EXPLORER - EXPORT REPORT\n")
                    f.write("=" * 55 + "\n")
                    f.write(f"Function   : {label}\n")
                    f.write(f"x          : {res['x']}\n")
                    f.write(f"Terms (n)  : {res['n']}\n")
                    f.write(f"Estimate   : {res['approx']:.10f}\n")
                    f.write(f"Real value : {res['reference']:.10f}\n")
                    f.write(f"Error      : {res['error']:.10f}\n\n")
                    if self.series_var.get():
                        f.write("SERIES BREAKDOWN\n")
                        f.write("-" * 55 + "\n")
                        f.write(self.series_var.get() + "\n\n")
                    f.write("TERM TABLE\n")
                    f.write("-" * 55 + "\n")
                    f.write(f"{'k':<4} {'Formula':<24} {'Term Value':<15} {'Running Total':<15}\n")
                    formulas = res.get("formulas") or [""] * len(res["terms"])
                    for k, (fm, tm, sm) in enumerate(zip(formulas, res["terms"], res["sums"]), start=1):
                        f.write(f"{k:<4} {fm:<24} {tm:<15.6f} {sm:<15.6f}\n")
                messagebox.showinfo("Export Complete", f"Text report saved to:\n{filepath}")
        except OSError as err:
            messagebox.showerror("Export Failed", f"Could not save file:\n{err}")

    def show_error(self, msg):
        self.error_var.set(msg)
        self.error_label.configure(bg=self.c["ERROR_BG"] if msg else self.c["BG"])


# Quick standalone test: run `python gui.py`
if __name__ == "__main__":
    window = tk.Tk()
    TaylorApp(window)
    window.mainloop()