# feature: F06
"""Independent arithmetic oracle for paired aggregate populations."""
import math
import statistics


def paired_moments(pairs):
    """Compute mathematical paired moments without consulting SQL results."""
    xs, ys = zip(*[(x, y) for x, y in pairs if x is not None and y is not None])
    cross = sum((x - statistics.mean(xs)) * (y - statistics.mean(ys))
                for x, y in zip(xs, ys))
    vx = sum((x - statistics.mean(xs)) ** 2 for x in xs)
    vy = sum((y - statistics.mean(ys)) ** 2 for y in ys)
    return cross / len(xs), cross / (len(xs) - 1), cross / math.sqrt(vx * vy)
