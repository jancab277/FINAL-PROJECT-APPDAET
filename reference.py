import math

def _sinc(x):
    if x == 0:
        return 1.0
    return math.sin(x) / x

_REFERENCE_FUNCTIONS = {
    "exp": math.exp,
    "ln": math.log,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "sinc": _sinc,
}

def reference_value(func, x):
    return _REFERENCE_FUNCTIONS[func](x)

def absolute_error(approx, reference):
    return abs(approx - reference)