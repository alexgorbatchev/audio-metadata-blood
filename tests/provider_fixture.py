"""Synthetic provider responses on an ephemeral loopback port."""

import base64
import json
from pathlib import Path
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from socketserver import TCPServer
from urllib.parse import parse_qs, urlsplit


class Fixture(BaseHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        if self.path == "/delayed-recognize" and len(sys.argv) == 2:
            assert json.loads(body)["signature"]["uri"].startswith("data:audio/vnd.shazam.sig;base64,")
            self.wait_for_disconnect("recognize")
        elif self.path == "/recognize":
            request = json.loads(body)
            assert request["signature"]["uri"].startswith("data:audio/vnd.shazam.sig;base64,")
            self.reply(
                {
                    "track": {
                        "key": "1",
                        "title": "Fixture Tune",
                        "subtitle": "Fixture Artist",
                        "genres": {"primary": "Electronic"},
                    }
                }
            )
        elif self.path == "/acoustid":
            fields = parse_qs(body.decode())
            assert fields["duration"] == ["4"]
            assert fields["client"] == ["fixture"]
            assert fields["fingerprint"][0]
            self.reply(
                {
                    "status": "ok",
                    "results": [
                        {
                            "score": 0.99,
                            "recordings": [
                                {
                                    "title": "Fixture Tune",
                                    "artists": [{"name": "Fixture Artist"}],
                                    "releases": [
                                        {"title": "Fixture Album", "date": {"year": 2024, "month": 8, "day": 9}}
                                    ],
                                }
                            ],
                        },
                        {"score": 0.8, "recordings": [{"title": "Wrong"}]},
                    ],
                }
            )
        else:
            self.send_error(404)

    def do_GET(self):
        url = urlsplit(self.path)
        if url.path == "/delayed-artwork" and len(sys.argv) == 2:
            self.wait_for_disconnect("artwork")
        elif url.path == "/itunes":
            term, = parse_qs(url.query)["term"]
            assert self.headers["User-Agent"] == "Audio Metadata Test"
            if term == "Cafe":
                self.reply({"results": [{"trackName": "Café", "artistName": "Béła"}]})
                return
            self.reply(
                {
                    "results": [
                        {"trackName": "Fixture Tune", "artistName": "Unrelated"},
                        {
                            "trackName": "Fixture Tune",
                            "artistName": "Fixture Artist",
                            "collectionName": "Fixture Album",
                            "releaseDate": "2024-08-09T00:00:00Z",
                        },
                    ]
                }
            )
        elif url.path == "/musicbrainz":
            assert parse_qs(url.query)["fmt"] == ["json"]
            self.reply(
                {
                    "recordings": [
                        {
                            "title": "Fixture Tune",
                            "artist-credit": [{"name": "Fixture Artist"}],
                            "releases": [{"id": "release-id", "title": "Fixture Album", "date": "2024-08-09"}],
                        }
                    ]
                }
            )
        elif url.path == "/covers/release/release-id":
            base = f"http://127.0.0.1:{self.server.server_port}"
            self.reply(
                {
                    "images": [
                        {"front": True, "approved": False, "image": f"{base}/rejected"},
                        {"front": False, "approved": True, "image": f"{base}/back"},
                        {"front": True, "approved": True, "image": f"{base}/front"},
                    ]
                }
            )
        elif url.path == "/front":
            self.reply_bytes(base64.b64decode(
                "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+X2ioAAAAASUVORK5CYII="
            ), "image/png")
        else:
            self.send_error(404)

    def wait_for_disconnect(self, name):
        root = Path(sys.argv[1])
        (root / f"{name}.started").touch()
        self.connection.settimeout(5)
        try:
            closed = self.connection.recv(1) == b""
        except ConnectionResetError:
            closed = True
        except TimeoutError:
            closed = False
        if closed:
            (root / f"{name}.closed").touch()

    def reply(self, obj):
        self.reply_bytes(json.dumps(obj).encode(), "application/json")

    def reply_bytes(self, body, content_type):
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class LoopbackServer(HTTPServer):
    def server_bind(self):
        TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address


with LoopbackServer(("127.0.0.1", 0), Fixture) as server:
    print(server.server_port, flush=True)
    server.serve_forever()
