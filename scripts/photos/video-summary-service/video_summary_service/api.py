"""Versioned local HTTP API for consolidated saved video enrichment."""

from contextlib import contextmanager
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import hmac
import logging
import os
import socket
from pathlib import Path, PurePosixPath
from urllib.parse import parse_qsl, unquote, urlsplit
from uuid import UUID

from .immich import enrich, gps_enrichment
from .photos import completed_photos
from .reader import by_video, catalog, consolidate

SCHEMA = "household_video_action_evaluation"
LOGGER = logging.getLogger(__name__)


@contextmanager
def read_database(timeout: str):
    """Use the host's configured libpq service in a bounded read-only transaction."""
    import psycopg

    with psycopg.connect(service="photo_pipeline", connect_timeout=10, autocommit=True) as db:
        with db.transaction():
            db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            db.execute("SELECT set_config('statement_timeout', %s, true)", (timeout,))
            yield db


def query_video(video: str) -> list[dict]:
    """Read one source-current result or the exact matches for a filename."""
    with read_database("20s") as db:
        results = by_video(db, SCHEMA, video)
    enrich(results)
    with read_database("8s") as db:
        gps_enrichment(db, results)
    consolidate(results)
    return results


def query_catalog(job: str, match: str | None) -> list[dict]:
    """List completed, source-current video results."""
    with read_database("20s") as db:
        return catalog(db, SCHEMA, job, match)


def video_identifier(value: str) -> str:
    """Accept an exact filename, UUID or a link to the same Immich deployment."""
    url = urlsplit(value)
    if url.netloc or url.scheme:
        if (url.scheme != "https" or url.hostname != "immich.app.home.panderosystems.com"
                or not url.path.startswith("/photos/")):
            raise ValueError("unsupported video identifier")
        return str(UUID(unquote(url.path.removeprefix("/photos/").strip("/"))))
    return PurePosixPath(value).name


def dispatch(target: str) -> tuple[HTTPStatus, dict]:
    """Match one documented endpoint and validate its query parameters."""
    try:
        url = urlsplit(target)
        pairs = parse_qsl(url.query, strict_parsing=True, max_num_fields=2, errors="strict")
    except ValueError:
        return HTTPStatus.BAD_REQUEST, {"error": "invalid_request"}
    params = dict(pairs)
    if url.netloc or len(params) != len(pairs) or any(
        len(value) > 1024 or any(ord(char) < 32 for char in value)
        for value in params.values()
    ):
        return HTTPStatus.BAD_REQUEST, {"error": "invalid_request"}
    match url.path:
        case "/healthz" if not params:
            return HTTPStatus.OK, {"status": "ok", "api_version": 1}
        case "/v1/videos" if set(params) == {"video"} and params["video"]:
            try:
                video = video_identifier(params["video"])
            except ValueError:
                return HTTPStatus.BAD_REQUEST, {"error": "invalid_video"}
            if not video:
                return HTTPStatus.BAD_REQUEST, {"error": "invalid_video"}
            rows = query_video(video)
        case "/v1/catalog" if (
            set(params) <= {"job", "match"} and params.get("job", "all") in {"all", "library", "backfill"}
        ):
            rows = query_catalog(params.get("job", "all"), params.get("match"))
        case "/v1/photos" if set(params) == {"profile"} and params["profile"]:
            rows = completed_photos(params["profile"])["frame_photos"]
        case "/healthz" | "/v1/videos" | "/v1/catalog" | "/v1/photos":
            return HTTPStatus.BAD_REQUEST, {"error": "invalid_request"}
        case _:
            return HTTPStatus.NOT_FOUND, {"error": "unknown_endpoint"}
    return HTTPStatus.OK, {"api_version": 1, "results": rows}


class Handler(BaseHTTPRequestHandler):
    """Serve GET over the private local socket. Never log media identifiers."""

    def log_message(self, *_args: object) -> None:
        pass

    def send_error(self, code: int, message: str | None = None, explain: str | None = None) -> None:
        self.write_json(code, {"error": HTTPStatus(code).name.lower()})

    def address_string(self) -> str:
        return "local"

    def setup(self) -> None:
        self.request.settimeout(10)
        super().setup()

    def write_json(self, status: int, data: dict) -> None:
        body = json.dumps(data, ensure_ascii=False, default=str, allow_nan=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        if getattr(self.server, 'bearer', None) and self.path != '/healthz':
            if not hmac.compare_digest(self.headers.get('Authorization', ''),
                                       'Bearer ' + self.server.bearer):
                self.write_json(HTTPStatus.UNAUTHORIZED, {'error': 'unauthorized'})
                return
        try:
            status, data = dispatch(self.path)
            self.write_json(status, data)
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            return
        except Exception as exc:
            LOGGER.warning("Saved video read failed (%s)", type(exc).__name__)
            self.write_json(HTTPStatus.SERVICE_UNAVAILABLE, {"error": "read_unavailable"})


class LocalServer(HTTPServer):
    """Adopt the Unix socket owned by systemd."""

    address_family = socket.AF_UNIX


def main() -> None:
    """Serve on the inherited private socket."""
    if os.environ.get('VIDEO_SUMMARY_LISTEN'):
        if os.environ['VIDEO_SUMMARY_LISTEN'] != '0.0.0.0:8080':
            raise SystemExit('Unsupported listener')
        bearer = Path(os.environ['VIDEO_SUMMARY_TOKEN_FILE']).read_text().strip()
        if len(bearer) < 32:
            raise SystemExit('A strong consumer token is required')
        with HTTPServer(('0.0.0.0', 8080), Handler) as server:
            server.bearer = bearer
            server.serve_forever()
        return
    if os.environ.get("LISTEN_PID") != str(os.getpid()) or os.environ.get("LISTEN_FDS") != "1":
        raise SystemExit("Start this service through its systemd socket")
    with LocalServer("", Handler, bind_and_activate=False) as server:
        server.socket.close()
        server.socket = socket.socket(fileno=3)
        if server.socket.family != socket.AF_UNIX or not server.socket.getsockopt(socket.SOL_SOCKET, socket.SO_ACCEPTCONN):
            raise SystemExit("Expected a listening Unix socket")
        server.serve_forever()


if __name__ == "__main__":
    main()
