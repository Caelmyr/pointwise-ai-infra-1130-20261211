"""HTTP views and operator actions backed by the same database services as CLI."""

from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from inspect import signature
import json
from urllib.parse import unquote, urlsplit

from . import capture, correlate, motor, register, review, sleeve
from .db import Refused, connect, packed

READ = {'tape': sleeve.tape_at, 'station': motor.observation, 'history': register.history,
        'frames': motor.epochs, 'compile': correlate.compile_ring, 'coverage': capture.coverage,
        'audit': review.check_press}
WRITE = {'feed': capture.put_piece, 'mount': sleeve.mount, 'align': register.align,
         'reindex': motor.reindex, 'gate': register.open_gate, 'start': motor.boot}
MAX_REQUEST = 512 * 1024


def listener(filename, host, port):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def answer(self, code, data):
            wire = packed(data).encode()
            self.send_response(code)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(wire)))
            self.end_headers()
            self.wfile.write(wire)

        def fields(self):
            length = int(self.headers.get('Content-Length', '0'))
            if not 1 <= length <= MAX_REQUEST:
                raise Refused('request body is missing or too large')
            body = json.loads(self.rfile.read(length))
            if not isinstance(body, dict):
                raise Refused('request must be a JSON object')
            return body

        def visit(self, verbs, writes):
            path = urlsplit(self.path).path
            if path == '/healthz' and not writes:
                self.answer(200, {'domain': 'press-marks', 'ready': True})
                return
            components = unquote(path).strip('/').split('/')
            if len(components) != 2 or components[0] not in verbs:
                self.answer(404, {'error': 'unknown panel action'})
                return
            which, name = components
            endpoint = verbs[which]
            try:
                body = self.fields() if writes else {}
                signature(endpoint).bind(None, name, **body)
                with closing(connect(filename)) as database:
                    answer = endpoint(database, name, **body)
            except (Refused, TypeError, ValueError) as exc:
                self.answer(400, {'error': str(exc)})
            else:
                self.answer(200, answer)

        def do_GET(self):
            self.visit(READ, False)

        def do_POST(self):
            self.visit(WRITE, True)

    return ThreadingHTTPServer((host, port), Handler)


def serve(filename, host='0.0.0.0', port=8080):
    with listener(filename, host, port) as server:
        server.serve_forever()
