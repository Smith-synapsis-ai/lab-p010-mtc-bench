"""A small HTTP-01 proxy in front of a server that has just been started. usage: retryproxy.py <listen port> <target port> ...

We start Traefik once per simulated day, and it tries to renew before its own web server answers the challenge path. The CA
would then see "404". This proxy asks again for up to 6 seconds, as if the server had been running all along.
"""
import http.client
import http.server
import sys
import threading
import time


def handler(target):
    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            end, status, body = time.monotonic() + 6, 502, b""
            while True:
                try:
                    c = http.client.HTTPConnection("127.0.0.1", target, timeout=3)
                    c.request("GET", self.path, headers={"Host": self.headers.get("Host", "")})
                    r = c.getresponse()
                    status, body = r.status, r.read()
                except OSError:
                    status, body = 502, b""
                if status == 200 or time.monotonic() > end:
                    break
                time.sleep(0.3)
            self.send_response(status)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass
    return H


ports = [int(x) for x in sys.argv[1:]]
for listen, target in zip(ports[::2], ports[1::2]):
    threading.Thread(target=http.server.ThreadingHTTPServer(("127.0.0.1", listen), handler(target)).serve_forever).start()
