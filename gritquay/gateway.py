from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import logging
import socket
import sqlite3
from uuid import uuid4

from psycopg_pool import PoolTimeout

from gritquay.config import BAYS
from gritquay.control import Control
from gritquay.faults import Rejection, ReplicaMismatch
from gritquay.gates import Admission
from gritquay.httpio import send
from gritquay.queue_status import QueueStatus
from gritquay.routes import serve_route
from gritquay.storage import Stations, sqlstate_error


class Gateway(ThreadingHTTPServer):
    request_queue_size = 128

    def __init__(self):
        self.stations = Stations()
        self.stations.setup()
        self.control = Control()
        self.control.setup()
        self.gates = {bay: Admission() for bay in BAYS}
        self.queue = QueueStatus()
        self.instance = uuid4().hex
        super().__init__(('0.0.0.0', 8080), Handler)

    def get_request(self):
        client, address = super().get_request()
        client.settimeout(5)
        return client, address


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.0'

    def route(self):
        try:
            serve_route(self)
        except Rejection as error:
            headers = {'Content-Range': f'bytes */{error.facts["total"]}'} if error.status == 416 else None
            send(self, error.status, {'error': error.code, **error.facts}, headers=headers)
        except (BrokenPipeError, ConnectionResetError, socket.timeout):
            self.close_connection = True
        except Exception as error:
            logging.exception('Could not serve %s %s', self.command, self.path)
            status = 503 if isinstance(error, (PoolTimeout, sqlite3.OperationalError, ReplicaMismatch)) \
                or sqlstate_error(error) else 500
            send(self, status, {'error': 'station_unavailable' if status == 503 else 'internal_error'})

    do_GET = route
    do_HEAD = route
    do_POST = route

    def log_message(self, message, *args):
        if len(args) > 1 and str(args[1]).startswith('5'):
            super().log_message(message, *args)


if __name__ == '__main__':
    Gateway().serve_forever()
