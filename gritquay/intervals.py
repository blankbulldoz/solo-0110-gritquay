import re

from gritquay.faults import Rejection

RANGE = re.compile(r'bytes=([0-9]{0,12})-([0-9]{0,12})\Z')


def select(total, requested):
    if requested is None:
        return 0, total
    match = RANGE.fullmatch(requested)
    if match:
        left, right = match.groups()
        if left:
            start = int(left)
            stop = min(total, int(right) + 1) if right else total
            if start < stop:
                return start, stop
        elif right and int(right) > 0:
            return max(0, total - int(right)), total
    raise Rejection(416, 'invalid_range', total=total)
