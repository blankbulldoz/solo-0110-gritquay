from concurrent.futures import ThreadPoolExecutor
import time

from gritquay.codec import fingerprint
from gritquay.config import SITES
from gritquay.journal import head
from gritquay.outbox import pending
from gritquay.storage import coherent


def snapshot(stations, site, bay):
    with stations.connection(site) as db:
        coherent(db)
        clock = db.execute('SELECT pg_current_snapshot()::text AS snapshot').fetchone()['snapshot']
        sampled_at_ns = time.time_ns()
        watermark = head(db, bay)
        batches = {
            'receipts': db.execute('SELECT ordinal, request, signature, origin, generation, result FROM event '
                                   'WHERE bay=%s ORDER BY ordinal', (bay,)).fetchall(),
            'parts': db.execute("SELECT roll, slot, sha256, encode(sha256(content), 'hex') AS actual_sha256, "
                                'octet_length(content) AS bytes FROM part WHERE bay=%s ORDER BY roll, slot',
                                (bay,)).fetchall(),
            'seals': db.execute('SELECT roll, count, bytes, sha256 FROM seal WHERE bay=%s ORDER BY roll',
                                (bay,)).fetchall(),
        }
        return dict(site=site, head=watermark, pending=pending(db, bay),
                    snapshot=clock, at_ns=sampled_at_ns,
                    fingerprints={key: fingerprint(rows) for key, rows in batches.items()},
                    **batches)


def reconcile(stations, bay, *, detail):
    with ThreadPoolExecutor(max_workers=2) as pool:
        stations_view = dict(zip(SITES, pool.map(lambda site: snapshot(stations, site, bay), SITES)))
    views = list(stations_view.values())
    result = {key: views[0]['fingerprints'][key] == views[1]['fingerprints'][key]
              for key in ('receipts', 'parts', 'seals')}
    result['bytes_match_declared'] = all(part['sha256'] == part['actual_sha256']
                                         for view in views for part in view['parts'])
    for view in views:
        view['counts'] = {key: len(view[key]) for key in ('receipts', 'parts', 'seals')}
        if not detail:
            for key in view['counts']:
                del view[key]
    return {'equal': all(result.values()), 'checks': result, 'sites': stations_view}
