import logging
import time

from psycopg import Error
from psycopg_pool import PoolTimeout
from redis.exceptions import RedisError

from gritquay.bus import Haul
from gritquay.config import BAYS
from gritquay.faults import Rejection, ReplicaMismatch
from gritquay.replica import materialize
from gritquay.storage import Stations


def main():
    logging.basicConfig(level=logging.INFO)
    stations, haul = Stations(pool_size=2), Haul()
    retry = dict.fromkeys(BAYS, 0.0)
    while True:
        worked = False
        for bay in BAYS:
            if time.monotonic() < retry[bay]:
                continue
            try:
                haul.ensure(bay)
                item = haul.receive(bay)
                if item:
                    identity, event = item
                    if event['bay'] != bay:
                        raise ReplicaMismatch('event sent to wrong bay')
                    materialize(stations, event)
                    haul.finish(bay, identity)
                    worked = True
            except (Error, PoolTimeout, RedisError, ReplicaMismatch, Rejection) as error:
                logging.warning('%s: %s', bay, error)
                retry[bay] = time.monotonic() + .2
        if not worked:
            time.sleep(.012)


if __name__ == '__main__':
    main()
