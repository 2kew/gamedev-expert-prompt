"""Build portable expressions for computed values near integer boundaries."""

from sys import float_info


def boundary(value, direction, scale=None):
    # Compare to the adjacent integer instead of adding an offset that could
    # move an already integral value. Allow two binary64 epsilons of roundoff.
    # Supply the original operand scale when a subtraction can cancel.
    scale = scale or f"abs({value})"
    adjacent = "ceil" if direction == "floor" else "floor"
    return (f"({adjacent}({value}) if abs({value} - {adjacent}({value})) "
            f"<= {2 * float_info.epsilon} * {scale} else {direction}({value}))")
