"""Image-space ordering of a single clearly separated row of native face boxes."""

from itertools import pairwise
from math import isfinite


def single_row(boxes: dict) -> list:
    """Return viewer-left to viewer-right IDs, or no order for ambiguous layouts."""
    if len(boxes) < 3:
        return []
    for box in boxes.values():
        if len(box) != 4 or not all(isfinite(v) for v in box):
            return []
        x, y, r, b = box
        if not (0 <= x < r <= 1 and 0 <= y < b <= 1):
            return []
    heights = [b - y for _, y, _, b in boxes.values()]
    overlap = min(b for _, _, _, b in boxes.values()) - max(
        y for _, y, _, _ in boxes.values()
    )
    if max(heights) > 1.6 * min(heights) or overlap < 0.2 * min(heights):
        return []
    ids = sorted(boxes, key=lambda fid: boxes[fid][0])
    for left, right in pairwise(ids):
        x, _, r, _ = boxes[left]
        xx, _, rr, _ = boxes[right]
        if not 0 <= xx - r <= 1.5 * max(r - x, rr - xx):
            return []
    return ids
