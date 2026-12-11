from contextlib import contextmanager
from threading import Condition
import time

from gritquay.faults import Rejection


class Admission:
    def __init__(self):
        self.changed = Condition()
        self.active = 0
        self.exclusive = False

    @contextmanager
    def writer(self):
        with self.changed:
            if not self.changed.wait_for(lambda: not self.exclusive, timeout=1.5):
                raise Rejection(503, 'handover_busy')
            self.active += 1
        try:
            yield
        finally:
            with self.changed:
                self.active -= 1
                self.changed.notify_all()

    @contextmanager
    def handover(self, deadline):
        with self.changed:
            if self.exclusive:
                raise Rejection(409, 'handover_in_progress')
            self.exclusive = True
        try:
            with self.changed:
                if not self.changed.wait_for(lambda: self.active == 0,
                                              timeout=max(0, deadline - time.monotonic())):
                    raise Rejection(409, 'writers_draining', active=self.active)
            yield
        finally:
            with self.changed:
                self.exclusive = False
                self.changed.notify_all()
