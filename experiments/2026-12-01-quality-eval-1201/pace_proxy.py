"""A transparent HTTP forwarder that spaces inference requests at least --min-interval seconds apart.

tool-eval-bench has no rate limit for the OpenAI-compatible adapter (`--parallel 1` bounds concurrency, not
rate), and the production run (README, "Light run on production") is capped at 0.3 requests per second. The
bench points at this proxy; every request is forwarded unchanged to the serving API, bytes in and bytes out
(method, path, headers, body; status, headers, streamed body), except that a POST to an inference endpoint
waits until the interval has passed since the previous one. Reads (`/metrics`, `/v1/models`, `/health`) are
forwarded at once and do not count. Each forwarded request is one JSON line in --log, so the request count
and the rate are on record. Nothing is retried, cached or rewritten.

  pace_proxy.py --listen 127.0.0.1:8902 --upstream 192.168.2.23:8000 --min-interval 3.5 \
      --interval-file pace.interval --log proxy.jsonl

With --interval-file, every inference request re-reads the interval from that file (one number, seconds), so
another process can slow the run without touching it; a missing or unparsable file means --min-interval.
Caveat: a paced request's wait happens before the upstream request is sent, so the bench's own latency for
that request includes the wait (at most the interval minus the natural gap). Scores do not depend on it.
"""
import argparse
import datetime
import http.client
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HOP_BY_HOP = ('connection', 'keep-alive', 'proxy-authenticate', 'proxy-authorization', 'te', 'trailers',
              'transfer-encoding', 'upgrade', 'host', 'content-length')
INFERENCE = ('/v1/chat/completions', '/v1/completions')


class Forwarder(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    upstream = None
    min_interval = 0.
    interval_file = None
    lock = threading.Lock()
    last = [0.]
    log = None

    def log_message(self, *_):
        pass

    def interval(self):
        if not self.interval_file:
            return self.min_interval
        try:
            return max(0., float(open(self.interval_file).read().strip()))
        except (OSError, ValueError):
            return self.min_interval

    def _forward(self):
        received = time.monotonic()
        length = int(self.headers.get('Content-Length') or 0)
        body = self.rfile.read(length) if length else None
        waited, interval = 0., None
        inference = self.command == 'POST' and self.path.partition('?')[0] in INFERENCE
        if inference:
            with self.lock:
                interval = self.interval()
                waited = max(0., interval - (time.monotonic() - self.last[0]))
                if waited:
                    time.sleep(waited)
                self.last[0] = time.monotonic()
        sent = time.monotonic()
        conn = http.client.HTTPConnection(self.upstream[0], self.upstream[1], timeout=3600)
        headers = {k: v for k, v in self.headers.items() if k.lower() not in HOP_BY_HOP}
        status, chunks, bytes_out, error = 0, 0, 0, None
        try:
            conn.request(self.command, self.path, body=body, headers=headers)
            response = conn.getresponse()
            status = response.status
            self.send_response(status)
            for key, value in response.getheaders():
                if key.lower() in ('content-length', 'transfer-encoding', 'connection', 'keep-alive'):
                    continue
                self.send_header(key, value)
            self.send_header('Connection', 'close')
            self.end_headers()
            while True:
                chunk = response.read1(65536)
                if not chunk:
                    break
                chunks += 1
                bytes_out += len(chunk)
                self.wfile.write(chunk)
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError) as reset:
            error = 'client went away: %s' % reset
        except Exception as failure:
            error = '%s: %s' % (type(failure).__name__, failure)
            if not status:
                try:
                    self.send_error(502, 'upstream failure')
                except Exception:
                    pass
        finally:
            conn.close()
        self.close_connection = True
        self.log.write(json.dumps({
            'at': datetime.datetime.now().astimezone().isoformat(timespec='milliseconds'),
            'method': self.command, 'path': self.path.partition('?')[0], 'status': status,
            'request_bytes': length, 'response_bytes': bytes_out, 'chunks': chunks, 'inference': inference,
            'interval_s': interval, 'waited_s': round(waited, 3),
            'upstream_s': round(time.monotonic() - sent, 3), 'total_s': round(time.monotonic() - received, 3),
            'error': error}) + '\n')
        self.log.flush()

    do_GET = do_POST = do_HEAD = do_DELETE = do_PUT = do_OPTIONS = _forward


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--listen', default='127.0.0.1:8902')
    parser.add_argument('--upstream', required=True, help='HOST:PORT of the serving API')
    parser.add_argument('--min-interval', type=float, default=3.5, help='seconds between inference POSTs')
    parser.add_argument('--interval-file', help='a file holding the interval in seconds, re-read per request')
    parser.add_argument('--log', required=True)
    args = parser.parse_args()
    Forwarder.upstream = (args.upstream.partition(':')[0], int(args.upstream.rpartition(':')[2]))
    Forwarder.min_interval = args.min_interval
    Forwarder.interval_file = args.interval_file
    Forwarder.log = open(args.log, 'a')
    Forwarder.log.write(json.dumps({'event': 'start', 'at': datetime.datetime.now().astimezone().isoformat(timespec='seconds'),
                                    'listen': args.listen, 'upstream': args.upstream, 'min_interval': args.min_interval,
                                    'interval_file': args.interval_file}) + '\n')
    Forwarder.log.flush()
    host, port = args.listen.partition(':')[0], int(args.listen.rpartition(':')[2])
    print('forwarding %s -> %s, inference POSTs at least %.2f s apart' % (args.listen, args.upstream, args.min_interval), flush=True)
    ThreadingHTTPServer((host, port), Forwarder).serve_forever()


if __name__ == '__main__':
    main()
