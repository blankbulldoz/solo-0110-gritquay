import logging
import sqlite3
import time

from psycopg import Error
from psycopg_pool import PoolTimeout
from redis.exceptions import RedisError

from gritquay.bus import Haul
from gritquay.config import BAYS
from gritquay.control import Control
from gritquay.outbox import due, ready, sent
from gritquay.storage import Stations


def relay_round(stations, haul, control, bay, pace):
    route = control.route(bay)
    with stations.connection(route['site']) as db:
        for record in ready(db, bay, pace['batch']):
            record.pop('sent_at')
            sequence = record['ordinal']
            if not due(db, bay, sequence):
                break
            haul.send(bay, record)
            sent(db, bay, sequence)


def main():
    logging.basicConfig(level=logging.INFO)
    stations, haul, control = Stations(pool_size=2), Haul(), Control()
    next_round = dict.fromkeys(BAYS, 0.0)
    while True:
        for bay in BAYS:
            if time.monotonic() < next_round[bay]:
                continue
            try:
                pace = control.pace(bay)
                if not pace['paused']:
                    relay_round(stations, haul, control, bay, pace)
                next_round[bay] = time.monotonic() + pace['period_ms'] / 1000
            except (RedisError, Error, PoolTimeout, sqlite3.Error) as error:
                logging.warning('%s: %s', bay, error)
                next_round[bay] = time.monotonic() + .2
        time.sleep(.005)


if __name__ == '__main__':
    main()
