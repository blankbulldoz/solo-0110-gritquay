from urllib.parse import parse_qs, urlsplit

from gritquay.bus import Haul
from gritquay.config import BAYS, SITES, SITE_LABELS
from gritquay.faults import Rejection
from gritquay.httpio import WEB, body, send
from gritquay.inputs import number, request, token
from gritquay.inspect import reconcile
from gritquay.journal import by_request, receipt
from gritquay.reads import inventory, read
from gritquay.transfer import handover, station_state
from gritquay.writes import submit

ASSETS = {'/': ('index.html', 'text/html'), '/quay.css': ('quay.css', 'text/css'),
          '/quay.js': ('quay.js', 'text/javascript')}


def query_after(query):
    raw = parse_qs(query).get('after', ['0'])[0]
    if not raw.isascii() or not raw.isdecimal() or len(raw) > 18:
        raise Rejection(400, 'invalid_field', field='after')
    return int(raw)


def serve_route(handler):
    app = handler.server
    url = urlsplit(handler.path)
    method = handler.command
    if method in ('GET', 'HEAD') and url.path in ASSETS:
        file, mime = ASSETS[url.path]
        return send(handler, 200, (WEB / file).read_bytes(), f'{mime}; charset=utf-8')
    if method == 'GET' and url.path == '/health':
        return send(handler, 200, {'ready': True, 'instance': app.instance})
    if method == 'GET' and url.path == '/quay/bays':
        return send(handler, 200, {'bays': BAYS, 'sites': SITE_LABELS})
    pieces = url.path.strip('/').split('/')
    if len(pieces) not in (3, 4) or pieces[0] != 'quay' or pieces[1] not in BAYS:
        raise Rejection(404, 'not_found')
    _, bay, action, *argument = pieces
    route = app.control.route(bay)
    if method in ('GET', 'HEAD'):
        return observe(handler, app, url.query, bay, route, action, argument)
    if method == 'POST' and not argument:
        return command(handler, app, bay, action)
    raise Rejection(404, 'not_found')


def observe(handler, app, query, bay, route, action, argument):
    if not argument and action in ('board', 'reconcile', 'trail'):
        if action == 'board':
            value = station_state(app.stations, bay, route)
            value['pace'] = app.control.pace(bay)
            value['messages'] = app.queue.get(bay)
        elif action == 'trail':
            value = app.control.history(bay, query_after(query))
        else:
            value = reconcile(app.stations, bay, detail=parse_qs(query).get('detail') == ['1'])
        return send(handler, 200, value)
    if len(argument) == 1 and action in ('roll', 'data', 'receipt'):
        identity = token(argument[0], action)
        headers = {'X-Grit-Station': route['site'], 'X-Grit-Generation': route['generation']}
        with app.stations.connection(route['site']) as db:
            if action == 'data':
                status, extra, value = read(db, bay, identity, handler.headers)
                mime = 'application/octet-stream'
                headers.update(extra)
            else:
                status, mime = 200, 'application/json; charset=utf-8'
                if action == 'roll':
                    value = inventory(db, bay, identity)
                else:
                    event = by_request(db, bay, identity)
                    if not event:
                        raise Rejection(404, 'receipt_unknown')
                    value = receipt(event)
        return send(handler, status, value, mime, headers)
    raise Rejection(404, 'not_found')


def command(handler, app, bay, action):
    payload = body(handler)
    if action == 'intake':
        identity, parsed = request(payload)
        with app.gates[bay].writer():
            route = app.control.route(bay)
            status, value = submit(app.stations, route['site'], route['generation'], bay, identity, parsed)
        return send(handler, status, value)
    if action == 'handover':
        generation = number(payload.get('generation'), 'generation', 1, 2**40)
        target = payload.get('target')
        if target not in SITES:
            raise Rejection(400, 'invalid_field', field='target')
        return send(handler, 200, handover(app.stations, app.control, app.gates[bay], bay, generation, target))
    if action == 'pace':
        expected = number(payload.get('revision'), 'revision', 1, 2**40)
        batch = number(payload.get('batch'), 'batch', 1, 64)
        period = number(payload.get('period_ms'), 'period_ms', 10, 200)
        paused = payload.get('paused')
        if type(paused) is not bool:
            raise Rejection(400, 'invalid_field', field='paused')
        return send(handler, 200, app.control.tune(bay, expected, paused=paused, batch=batch, period_ms=period))
    raise Rejection(404, 'not_found')
