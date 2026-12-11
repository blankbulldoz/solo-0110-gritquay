import time
from uuid import uuid4

from drill.client import bay_call, part, seal


def new_roll(prefix):
    return f'{prefix}-{uuid4().hex[:10]}'


def published(bay, prefix='sample', widths=(11, 19, 8)):
    roll = new_roll(prefix)
    parts = [bytes([65 + index % 26]) * length for index, length in enumerate(widths)]
    for index in reversed(range(len(parts))):
        bay_call(bay, 'intake', part(roll, index, parts[index]), expect=201)
    bay_call(bay, 'intake', seal(roll, parts), expect=201)
    return roll, parts


def set_pace(bay, *, paused=False, batch=24, period_ms=25):
    _, value = bay_call(bay, 'board')
    return bay_call(bay, 'pace', dict(revision=value['pace']['revision'], paused=paused,
                                      batch=batch, period_ms=period_ms))[1]


def await_alignment(bay, seconds=15):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        _, value = bay_call(bay, 'board')
        if value['caught_up']:
            return value
        time.sleep(.045)
    raise RuntimeError(f'{bay} did not catch up, last state {value}')
