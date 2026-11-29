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

from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
from matplotlib.backends.backend_pdf import PdfPages

import plotting
from plotting import draw_comparison, draw_partial_curves, export_figure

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
        root.title("Taylor Series Mathematical Explorer")
        root.geometry("1150x740")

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

        self._build_widgets()
        self.update_limits()

    # ---------------- layout ----------------
    def _build_widgets(self):
        # Top: inputs
        top = ttk.Frame(self.root, padding=10)
        top.pack(fill="x")

        ttk.Label(top, text="Function:").grid(row=0, column=0, padx=(0, 4))
        combo = ttk.Combobox(top, textvariable=self.func_var, state="readonly",
                             values=list(self.label_to_key), width=10)
        combo.grid(row=0, column=1, padx=(0, 12))
        combo.bind("<<ComboboxSelected>>", lambda e: self.update_limits())

        ttk.Label(top, text="x:").grid(row=0, column=2, padx=(0, 4))
        ttk.Entry(top, textvariable=self.x_var, width=8).grid(row=0, column=3, padx=(0, 12))

        ttk.Label(top, text="Terms:").grid(row=0, column=4, padx=(0, 4))
        ttk.Entry(top, textvariable=self.n_var, width=6).grid(row=0, column=5, padx=(0, 12))

        ttk.Button(top, text="Calculate", command=self.on_calculate).grid(row=0, column=6, padx=(0, 8))
        ttk.Button(top, text="Export", command=self.on_export).grid(row=0, column=7, padx=(0, 12))

        ttk.Checkbutton(top, text="Show partial sums on graph", variable=self.partial_var,
                        command=self.on_calculate).grid(row=0, column=8)

        ttk.Label(top, textvariable=self.hint_var, foreground="gray").grid(
            row=1, column=0, columnspan=9, sticky="w", pady=(6, 0))

        # Bottom: error message area
        ttk.Label(self.root, textvariable=self.error_var, foreground="red",
                  padding=(10, 4)).pack(side="bottom", fill="x")

        # Middle: left (text) and right (graph)
        body = ttk.Frame(self.root, padding=(10, 0))
        body.pack(fill="both", expand=True)
        left = ttk.Frame(body)
        left.pack(side="left", fill="both", expand=True)
        right = ttk.Frame(body)
        right.pack(side="right", fill="both", expand=True)

        # Results
        results = ttk.LabelFrame(left, text="Results", padding=8)
        results.pack(fill="x", pady=(0, 8))
        rows = [("x", "x"), ("Terms", "n"), ("Estimate", "estimate"),
                ("Real value", "real"), ("Error", "error")]
        for i, (text, key) in enumerate(rows):
            ttk.Label(results, text=text + ":").grid(row=i, column=0, sticky="w")
            ttk.Label(results, textvariable=self.result_vars[key]).grid(
                row=i, column=1, sticky="w", padx=10)

        # Series breakdown
        series = ttk.LabelFrame(left, text="Series", padding=8)
        series.pack(fill="x", pady=(0, 8))
        ttk.Label(series, textvariable=self.series_var, font=("Consolas", 10),
                  wraplength=520, justify="left").pack(anchor="w")

        # Term table
        table = ttk.LabelFrame(left, text="Term table", padding=8)
        table.pack(fill="both", expand=True)
        cols = ("k", "formula", "term", "total")
        self.tree = ttk.Treeview(table, columns=cols, show="headings", height=8)
        for col, head, width in (("k", "k", 40), ("formula", "Term formula", 150),
                                 ("term", "Term value", 120), ("total", "Running total", 120)):
            self.tree.heading(col, text=head)
            self.tree.column(col, width=width, anchor="center")
        scroll = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

        # Graph + interactive zoom/pan toolbar
        self.fig = Figure(figsize=(6, 4.5), dpi=100)
        self.ax = self.fig.add_subplot(111)
        self.ax.set_title("Press Calculate to draw the graph")
        self.canvas = FigureCanvasTkAgg(self.fig, master=right)
        self.canvas.get_tk_widget().pack(fill="both", expand=True)

        toolbar_frame = ttk.Frame(right)
        toolbar_frame.pack(fill="x")
        self.toolbar = NavigationToolbar2Tk(self.canvas, toolbar_frame)
        self.toolbar.update()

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
            self.tree.insert("", "end", values=(k, f, f"{t:.6f}", f"{s:.6f}"))

    def show_series(self, result):
        """Fill the Series panel (general, n-term, substituted, evaluated)."""
        lines = [result.get("general", ""), result.get("n_terms_text", ""),
                 result.get("substituted", ""), result.get("evaluated", "")]
        text = "\n".join(line for line in lines if line)
        self.series_var.set(text or "(series text not available yet)")

    def show_plot(self, func, result):
        draw_comparison(self.ax, func, result["n"], result["x"], result["approx"])
        if self.partial_var.get():
            draw_partial_curves(self.ax, func, result["n"], x_value=result["x"])
        self.canvas.draw()

    def _export_pdf_report(self, filepath):
        """Generate a clean, non-overlapping single-page PDF report."""
        res = self.last_result
        func = self.last_func
        label = FUNCTIONS[func]["label"]

        pdf_fig = Figure(figsize=(8.5, 11.0), dpi=150)

        # Title banner
        pdf_fig.text(
            0.5, 0.965,
            "Taylor Series Mathematical Explorer — Complete Report",
            ha="center", va="top", fontsize=14, fontweight="bold",
        )
        pdf_fig.text(
            0.5, 0.942,
            f"Function: {label}   |   x = {res['x']}   |   Terms (n) = {res['n']}",
            ha="center", va="top", fontsize=10, color="#333333",
        )

        # 1. Top-Left: Results Summary (compact width so it never touches the graph)
        results_text = (
            "RESULTS SUMMARY\n"
            "──────────────────────────\n"
            f"x          : {res['x']}\n"
            f"Terms (n)  : {res['n']}\n"
            f"Estimate   : {res['approx']:.10f}\n"
            f"Real value : {res['reference']:.10f}\n"
            f"Error      : {res['error']:.10f}"
        )
        pdf_fig.text(
            0.07, 0.905, results_text,
            ha="left", va="top", fontsize=8.5, family="monospace",
            bbox=dict(boxstyle="round,pad=0.6", facecolor="#f7f9fc", edgecolor="#cccccc"),
        )

        # 2. Top-Right: Comparison Graph
        ax_graph = pdf_fig.add_axes([0.50, 0.65, 0.43, 0.255])
        draw_comparison(ax_graph, func, res["n"], res["x"], res["approx"])
        if self.partial_var.get():
            draw_partial_curves(ax_graph, func, res["n"], x_value=res["x"])
        ax_graph.title.set_fontsize(9)
        ax_graph.xaxis.label.set_fontsize(8)
        ax_graph.yaxis.label.set_fontsize(8)
        ax_graph.tick_params(labelsize=7)
        leg = ax_graph.get_legend()
        if leg:
            for text in leg.get_texts():
                text.set_fontsize(6.5)

        # 3. Middle: Full-Width Wrapped Series Breakdown (prevents overlapping or clipping)
        raw_series = self.series_var.get().splitlines()
        wrapped_lines = []
        for line in raw_series:
            wrapped_lines.extend(
                textwrap.wrap(line, width=88, subsequent_indent="    ") or [""]
            )
        if len(wrapped_lines) > 10:
            wrapped_lines = wrapped_lines[:9] + ["    ..."]

        series_box_text = "SERIES BREAKDOWN\n" + "\n".join(wrapped_lines)
        pdf_fig.text(
            0.07, 0.595, series_box_text,
            ha="left", va="top", fontsize=8.0, family="monospace",
            bbox=dict(boxstyle="round,pad=0.55", facecolor="#f7f9fc", edgecolor="#cccccc"),
        )

        # 4. Bottom: Term-by-Term Breakdown Table
        ax_table = pdf_fig.add_axes([0.07, 0.04, 0.86, 0.39])
        ax_table.axis("off")
        ax_table.set_title("Term-by-Term Breakdown", loc="left", fontsize=10, fontweight="bold", pad=4)

        formulas = res.get("formulas") or [""] * len(res["terms"])
        cell_rows = [
            [str(k), fm, f"{tm:.6f}", f"{sm:.6f}"]
            for k, (fm, tm, sm) in enumerate(zip(formulas, res["terms"], res["sums"]), start=1)
        ]

        tbl = ax_table.table(
            cellText=cell_rows,
            colLabels=["k", "Term Formula", "Term Value", "Running Total"],
            colWidths=[0.08, 0.44, 0.24, 0.24],
            loc="upper center",
            cellLoc="center",
        )
        tbl.auto_set_font_size(False)
        tbl.set_fontsize(8)
        row_scale = 1.25 if len(cell_rows) <= 12 else 0.95
        tbl.scale(1.0, row_scale)

        for col_idx in range(4):
            header_cell = tbl[(0, col_idx)]
            header_cell.set_facecolor("#1f77b4")
            header_cell.get_text().set_color("white")
            header_cell.get_text().set_weight("bold")

        with PdfPages(filepath) as pdf:
            pdf.savefig(pdf_fig)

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
        """Display the validation message (empty string clears it)."""
        self.error_var.set(msg)


# Quick standalone test: run `python gui.py`
if __name__ == "__main__":
    window = tk.Tk()
    TaylorApp(window)
    window.mainloop()