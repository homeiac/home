"""Evaluate provisioned video progress queries at Prometheus's current time."""

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import urlopen


def endpoint(prometheus_url: str, eta_query: str, face_queries: tuple[str, ...] = ()) -> type[BaseHTTPRequestHandler]:
    """Serve only provisioned instant queries without a caller timestamp."""
    upstreams = {
        query: f"{prometheus_url.rstrip('/')}/api/v1/query?" + urlencode({"query": query,"timeout":"5s"})
        for query in (eta_query,*face_queries)
    }

    class CurrentEta(BaseHTTPRequestHandler):
        def send_json(self, status: int, body: bytes) -> None:
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def send_error_json(self, status: int, error: str) -> None:
            self.send_json(status, json.dumps({"status": "error", "error": error}).encode())

        def do_GET(self) -> None:
            url = urlsplit(self.path)
            if url.path == "/-/ready":
                self.send_json(200, b"{}")
                return
            if url.path != "/api/v1/query":
                self.send_error_json(404, "Only current video progress queries are available")
                return
            # Grafana supplies the picked end via time. Omitting it is what
            # makes Prometheus use its own current clock, including for time().
            queries = parse_qs(url.query).get("query", [])
            if len(queries) != 1 or queries[0] not in upstreams:
                self.send_error_json(400, "This query is outside the provisioned allowlist")
                return
            try:
                with urlopen(upstreams[queries[0]], timeout=7) as response:
                    self.send_json(response.status, response.read())
            except HTTPError as exc:
                with exc:
                    self.send_json(exc.code, exc.read())
            except (TimeoutError, URLError):
                self.send_error_json(502, "Prometheus unavailable")

        def log_request(self, code: int | str = "-", size: int | str = "-") -> None:
            # Avoid emitting the long expression and historical dashboard time.
            if str(code) != "200":
                self.log_message("ETA request returned %s", code)

    return CurrentEta


if __name__ == "__main__":
    query = Path(__file__).with_name("eta.promql").read_text().strip()
    face_queries = tuple(Path(__file__).with_name("face-backfill-live.promql").read_text().splitlines())
    with ThreadingHTTPServer(("0.0.0.0", 8080), endpoint(os.environ["PROMETHEUS_URL"], query, face_queries)) as server:
        server.serve_forever()
