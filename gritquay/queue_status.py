from redis.exceptions import RedisError

from gritquay.bus import Haul


class QueueStatus:
    def __init__(self):
        self.haul = Haul()

    def get(self, bay):
        try:
            return dict(self.haul.counts(bay), available=True)
        except RedisError:
            return {'available': False}
