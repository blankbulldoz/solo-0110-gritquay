from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from gritquay.config import SITES, dsn


class Stations:
    def __init__(self, pool_size=12):
        self.pools = {
            site: ConnectionPool(dsn(site), min_size=1, max_size=pool_size, timeout=2,
                                 kwargs={'row_factory': dict_row}, open=False)
            for site in SITES
        }
        for pool in self.pools.values():
            pool.open()

    def connection(self, site):
        return self.pools[site].connection()

    def setup(self):
        schema = (Path(__file__).parent / 'sql' / 'schema.sql').read_text()
        for site in SITES:
            with self.connection(site) as db:
                db.execute(schema)


def sqlstate_error(error):
    return isinstance(error, (psycopg.OperationalError, psycopg.InterfaceError))


def coherent(db):
    db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')


def write_lock(db, bay):
    db.execute('SELECT pg_advisory_xact_lock(hashtext(%s))', (bay,))
