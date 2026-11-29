"""plotting.py - Matplotlib graph helpers for the Taylor Series Mathematical Explorer

Draws the real function curve, the n-term Taylor polynomial estimate,
the evaluated point markers, and color-graded partial sum curves S1..Sn-1.
Supports unlimited x ranges, sin(x)/x (sinc), and high-resolution image export.
"""

import math
import matplotlib.cm as cm

# ---------------------------------------------------------------------------
# Function metadata (default viewing hints & mathematical domain boundaries)
# ---------------------------------------------------------------------------
FUNC_INFO = {
    "exp": {
        "label": "e^x",
        "default_min": -2.0,
        "default_max": 2.0,
        "domain_min": None,
        "domain_max": None,
    },
    "ln": {
        "label": "ln(x)",
        "default_min": 0.2,
        "default_max": 2.0,
        "domain_min": 1e-4,  # ln(x) is only defined for x > 0
        "domain_max": None,
    },
    "sin": {
        "label": "sin(x)",
        "default_min": -2.0,
        "default_max": 2.0,
        "domain_min": None,
        "domain_max": None,
    },
    "cos": {
        "label": "cos(x)",
        "default_min": -2.0,
        "default_max": 2.0,
        "domain_min": None,
        "domain_max": None,
    },
    "tan": {
        "label": "tan(x)",
        "default_min": -1.2,
        "default_max": 1.2,
        "domain_min": -math.pi / 2 + 0.05,
        "domain_max": math.pi / 2 - 0.05,
    },
    "sinc": {
        "label": "sin(x)/x",
        "default_min": -6.0,
        "default_max": 6.0,
        "domain_min": None,
        "domain_max": None,
    },
    "sin(x)/x": {
        "label": "sin(x)/x",
        "default_min": -6.0,
        "default_max": 6.0,
        "domain_min": None,
        "domain_max": None,
    },
}


# ---------------------------------------------------------------------------
# Math evaluation helpers (with group module integration + safe fallbacks)
# ---------------------------------------------------------------------------
def _real_value(func, x):
    """Evaluate the true function at x, handling removable discontinuity at x = 0 for sinc."""
    if func == "exp":
        return math.exp(x)
    if func == "ln":
        if x <= 0:
            raise ValueError("ln(x) is only defined for x > 0.")
        return math.log(x)
    if func == "sin":
        return math.sin(x)
    if func == "cos":
        return math.cos(x)
    if func == "tan":
        return math.tan(x)
    if func in ("sinc", "sin(x)/x"):
        return 1.0 if abs(x) < 1e-12 else math.sin(x) / x
    raise ValueError(f"Unsupported function: {func}")


def _temp_approximate(func, x, n):
    """Fallback n-term Taylor polynomial evaluation."""
    if func == "exp":
        return sum((x ** k) / math.factorial(k) for k in range(n))
    if func == "ln":
        if x <= 0:
            raise ValueError("ln(x) is only defined for x > 0.")
        return sum(((-1) ** (k - 1)) * ((x - 1.0) ** k) / k for k in range(1, n + 1))
    if func == "sin":
        return sum(((-1) ** k) * (x ** (2 * k + 1)) / math.factorial(2 * k + 1) for k in range(n))
    if func == "cos":
        return sum(((-1) ** k) * (x ** (2 * k)) / math.factorial(2 * k) for k in range(n))
    if func == "tan":
        # Bernoulli-based coefficients up to first 6 odd terms
        coeffs = [
            1.0,
            1.0 / 3.0,
            2.0 / 15.0,
            17.0 / 315.0,
            62.0 / 2835.0,
            1382.0 / 155925.0,
        ]
        limit = min(n, len(coeffs))
        return sum(coeffs[k] * (x ** (2 * k + 1)) for k in range(limit))
    if func in ("sinc", "sin(x)/x"):
        return sum(((-1) ** k) * (x ** (2 * k)) / math.factorial(2 * k + 1) for k in range(n))
    raise ValueError(f"Unsupported function: {func}")


try:
    from series import approximate as _group_approximate

    def _approximate(func, x, n):
        try:
            return _group_approximate(func, x, n)
        except ValueError:
            if func in ("sinc", "sin(x)/x"):
                return _temp_approximate(func, x, n)
            raise
except ImportError:
    _approximate = _temp_approximate


# ---------------------------------------------------------------------------
# Plot range & curve generation
# ---------------------------------------------------------------------------
def _compute_plot_range(func, x_value=0.0, x_min=None, x_max=None):
    """Determine [low, high] x-axis bounds with no artificial -2 to 2 cap."""
    info = FUNC_INFO.get(func, FUNC_INFO["exp"])
    low = x_min if x_min is not None else info["default_min"]
    high = x_max if x_max is not None else info["default_max"]

    # Automatically expand window to include x_value with comfortable margin
    if x_min is None and x_value < low:
        margin = max(1.0, abs(x_value) * 0.25)
        low = x_value - margin
    if x_max is None and x_value >= high:
        margin = max(1.0, abs(x_value) * 0.25)
        high = x_value + margin

    # Enforce true mathematical domain boundaries (e.g., x > 0 for ln(x))
    if info["domain_min"] is not None:
        low = max(low, info["domain_min"])
    if info["domain_max"] is not None:
        high = min(high, info["domain_max"])

    if low >= high:
        high = low + 1.0

    return low, high


def curve_points(func, n, x_min, x_max, steps=400):
    """Generate (xs, approx_ys, real_ys) across [x_min, x_max]."""
    xs = []
    approx_ys = []
    real_ys = []
    step_size = (x_max - x_min) / max(steps - 1, 1)

    for i in range(steps):
        x = x_min + i * step_size
        try:
            y_real = _real_value(func, x)
            y_approx = _approximate(func, x, n)
        except (ValueError, OverflowError):
            continue
        if math.isfinite(y_real) and math.isfinite(y_approx):
            xs.append(x)
            approx_ys.append(y_approx)
            real_ys.append(y_real)

    return xs, approx_ys, real_ys


# ---------------------------------------------------------------------------
# Main drawing & export functions
# ---------------------------------------------------------------------------
def draw_comparison(ax, func, n, x_value, approx_value, x_min=None, x_max=None):
    """Clear ax and draw the real function, Taylor estimate, and evaluated points."""
    ax.clear()
    info = FUNC_INFO.get(func, {"label": func})
    label = info["label"]

    low, high = _compute_plot_range(func, x_value, x_min, x_max)
    xs, approx_ys, real_ys = curve_points(func, n, low, high, steps=400)
    real_at_x = _real_value(func, x_value)

    # Plot main curves
    ax.plot(xs, real_ys, color="#1f77b4", linewidth=2.2, label=f"Real {label}", zorder=3)
    ax.plot(
        xs,
        approx_ys,
        color="#ff7f0e",
        linestyle="--",
        linewidth=2.0,
        label=f"Taylor estimate ({n} terms)",
        zorder=4,
    )

    # Vertical guide line & point markers at x_value
    ax.axvline(x_value, color="gray", linestyle=":", linewidth=1.0, zorder=2)
    ax.scatter([x_value], [real_at_x], color="green", s=45, zorder=5, label="Real value at x")
    ax.scatter(
        [x_value],
        [approx_value],
        color="red",
        marker="x",
        s=75,
        linewidths=2.0,
        zorder=6,
        label="Estimate at x",
    )

    # Smart y-axis scaling so polynomial divergence far from 0 doesn't flatten the real curve
    anchor_ys = list(real_ys) + [real_at_x, approx_value]
    if anchor_ys:
        y_low = min(anchor_ys)
        y_high = max(anchor_ys)
        span = max(y_high - y_low, 1.0)
        pad_bottom = span * 0.12
        pad_top = span * 0.18
        ax.set_ylim(y_low - pad_bottom, y_high + pad_top)

    ax.set_xlim(low, high)
    ax.set_title(f"{label}: real value vs. {n}-term estimate")
    ax.set_xlabel("x")
    ax.set_ylabel("y")
    ax.grid(True, linestyle="--", alpha=0.25)
    ax.legend(loc="upper left")


def draw_partial_curves(ax, func, n, x_min=None, x_max=None, x_value=0.0):
    """Draw color-graded partial sum curves S1..Sn-1 so convergence is clearly visible."""
    if n <= 1:
        return

    low, high = _compute_plot_range(func, x_value, x_min, x_max)
    for k in range(1, n):
        xs, approx_ys, _ = curve_points(func, k, low, high, steps=300)
        shade = cm.Blues(0.28 + 0.55 * (k / max(n, 1)))
        ax.plot(
            xs,
            approx_ys,
            color=shade,
            alpha=0.55,
            linewidth=1.15,
            zorder=1,
            label="Partial sums S1..Sn-1" if k == 1 else None,
        )
    ax.legend(loc="upper left")


def export_figure(fig, filepath, dpi=300):
    """Save the Matplotlib figure to disk at high resolution."""
    fig.savefig(filepath, dpi=dpi, bbox_inches="tight")