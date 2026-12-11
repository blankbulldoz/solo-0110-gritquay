import json
import os

from redis import Redis
from redis.exceptions import ResponseError

from gritquay.codec import encode
from gritquay.config import QUEUE_GROUP


def stream(bay):
    return f'gritquay:haul:{bay}'


class Haul:
    def __init__(self):
        self.client = Redis.from_url(os.environ['GRIT_QUEUE'], decode_responses=True,
                                     socket_timeout=1, socket_connect_timeout=1)

    def ensure(self, bay):
        try:
            self.client.xgroup_create(stream(bay), QUEUE_GROUP, id='0', mkstream=True)
        except ResponseError as error:
            if not str(error).startswith('BUSYGROUP'):
                raise

    def send(self, bay, event):
        return self.client.xadd(stream(bay), {'event': encode(event)})

    def receive(self, bay):
        for cursor in ('0', '>'):
            result = self.client.xreadgroup(QUEUE_GROUP, 'single-receiver', {stream(bay): cursor}, count=1)
            if result and result[0][1]:
                identity, record = result[0][1][0]
                return identity, json.loads(record['event'])
        return None

    def finish(self, bay, identity):
        with self.client.pipeline(transaction=True) as pipe:
            pipe.xack(stream(bay), QUEUE_GROUP, identity)
            pipe.xdel(stream(bay), identity)
            pipe.execute()

    def counts(self, bay):
        return {'queued': self.client.xlen(stream(bay)),
                'claimed': self.client.xpending(stream(bay), QUEUE_GROUP)['pending']}
