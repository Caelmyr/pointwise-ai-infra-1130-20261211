from contextlib import closing, redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

from duomark import sleeve
from duomark.__main__ import main
from duomark.db import connect
from duomark.http import listener
from support import build


class TestInterfaces(unittest.TestCase):
    def test_real_cli_transfers_to_independent_restartable_press(self):
        project = Path(__file__).resolve().parents[1]
        env = {**os.environ, 'PYTHONPATH':str(project/'src'), 'PYTHONDONTWRITEBYTECODE':'1'}
        with TemporaryDirectory() as temporary:
            producer = Path(temporary) / 'producer.db'
            receiver = Path(temporary) / 'receiver.db'
            with closing(connect(producer)) as writer:
                build(writer)

            def run(filename, *args, stdin=None):
                invocation = [sys.executable,'-m','duomark','--db',str(filename),*args]
                return subprocess.run(invocation, text=True, input=stdin, check=True, env=env,
                                      cwd=project, capture_output=True).stdout

            wire = StringIO()
            with redirect_stdout(wire):
                self.assertEqual(main(['--db', str(producer), 'export', 'scan']), 0)
            tape = wire.getvalue()
            installed = json.loads(run(receiver, 'mount', 'field', '-', stdin=tape))
            self.assertEqual(installed['stamp'], json.loads(tape)['stamp'])
            score = json.loads(run(receiver, 'density', 'field', '1'))
            self.assertEqual(score['signal'], 5)
            with closing(connect(receiver)) as reader:
                self.assertEqual(reader.execute('SELECT COUNT(*) FROM rings').fetchone()[0], 0)

    def test_http_uses_actual_gate_and_preserves_stored_receipt(self):
        with TemporaryDirectory() as directory:
            db = Path(directory) / 'press.db'
            with closing(connect(':memory:')) as origin:
                build(origin)
                tape = sleeve.make_tape(origin, 'scan')
            with listener(db, '127.0.0.1', 0) as server:
                worker = threading.Thread(target=server.serve_forever, kwargs={'poll_interval':0.01})
                worker.start()
                opener = build_opener(ProxyHandler({}))
                endpoint = f'http://127.0.0.1:{server.server_port}'

                def run(path, data=None):
                    payload = json.dumps(data).encode() if data is not None else None
                    with opener.open(Request(endpoint+path, data=payload), timeout=3) as reply:
                        return json.load(reply)

                try:
                    self.assertTrue(run('/healthz')['ready'])
                    self.assertEqual(run('/mount/field', {'tape':tape})['stamp'], tape['stamp'])
                    run('/start/unit', dict(mounted='field', physical=0, origin=0, hand=1))
                    receipt = run('/align/unit', {'operation':'job'})
                    self.assertEqual(run('/gate/unit', {'operation':'job'})['physical'], 1)
                    self.assertEqual(run('/reindex/unit', dict(origin=2, hand=-1))['physical'], 1)
                    self.assertEqual(run('/align/unit', {'operation':'job'}), receipt)
                    with self.assertRaises(HTTPError) as denied:
                        run('/gate/unit', {'operation':'job'})
                    self.assertEqual(denied.exception.code, 400)
                    denied.exception.close()
                    self.assertEqual(run('/history/unit'), [receipt])
                finally:
                    server.shutdown()
                    worker.join()

    def test_concurrent_workers_commit_exactly_one_real_movement_for_one_order(self):
        from concurrent.futures import ThreadPoolExecutor
        from duomark import motor, register
        from support import EIGHT, start

        with TemporaryDirectory() as directory:
            filename = Path(directory) / 'shared.sqlite3'
            with closing(connect(filename)) as first:
                build(first, width=8, pieces=[EIGHT])
                initial = start(first, physical=2)
            peers = threading.Barrier(2, timeout=3)

            def step():
                with closing(connect(filename)) as next_db:
                    peers.wait()
                    return register.align(next_db, 'press', 'same-job', 'preload')

            with ThreadPoolExecutor(max_workers=2) as pool:
                requests = [pool.submit(step) for _ in range(2)]
                answers = [future.result(timeout=5) for future in requests]
            self.assertEqual(answers[0], answers[1])
            with closing(connect(filename)) as final:
                current = motor.observation(final, 'press')
                history = register.history(final, 'press')
                permit = register.open_gate(final, 'press', 'same-job')
            self.assertEqual(len(history), 1)
            self.assertEqual(history[0]['travel'], 3)
            self.assertEqual(history[0]['physical_before'], initial['physical'])
            self.assertEqual(current['physical'], permit['physical'])
            self.assertEqual(permit['receipt'], answers[0]['receipt'])
