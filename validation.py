import math
from config import FUNCTIONS


def parse_x(text):
    cleaned = str(text).strip()
    if not cleaned:
        raise ValueError("Please enter a value for x.")

    try:
        x_value = float(cleaned)
    except ValueError:
        raise ValueError("x must be a valid number.")

    if not math.isfinite(x_value):
        raise ValueError("x must be a finite real number.")

    return x_value


def parse_n(text):
    cleaned = str(text).strip()
    if not cleaned:
        raise ValueError("Please enter the number of terms.")

    try:
        n_value = int(cleaned)
    except ValueError:
        raise ValueError("Number of terms must be a whole number.")

    return n_value


def validate_inputs(func, x_text, n_text):
    if func not in FUNCTIONS:
        raise ValueError(f"Unsupported function: {func}")

    cfg = FUNCTIONS[func]
    label = cfg["label"]

    x_value = parse_x(x_text)
    n_value = parse_n(n_text)

    if func == "ln" and x_value <= 0:
        raise ValueError("For ln(x), x must be greater than 0.")

    domain_min = cfg.get("domain_min")
    domain_max = cfg.get("domain_max")

    if domain_min is not None and x_value < domain_min:
        raise ValueError(f"For {label}, x must be at least {domain_min:.4f}.")
    if domain_max is not None and x_value > domain_max:
        raise ValueError(f"For {label}, x must be at most {domain_max:.4f}.")

    max_terms = cfg.get("max_terms", 20)
    if not 1 <= n_value <= max_terms:
        raise ValueError(f"For {label}, number of terms must be between 1 and {max_terms}.")

    return x_value, n_value
