"""Versioned local HTTP API for consolidated saved video enrichment."""

from contextlib import contextmanager
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, HTTPServer, ThreadingHTTPServer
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
from .reader import by_video, catalog
from . import query_registry
from . import publications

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


def query_inputs(video: str) -> list[dict]:
    """Capture current structured evidence without composing any summary prose."""
    with read_database("20s") as db:
        results = by_video(db, SCHEMA, video)
    from .frame_metadata import recover
    for item in results:item['native_frames']=recover(item)
    enrich(results)
    with read_database("8s") as db:
        gps_enrichment(db, results)
    return results


def query_video(video: str) -> list[dict]:
    """Return only a saved composition matching this captured evidence revision."""
    results=query_inputs(video)
    with read_database('8s') as db:
        publications.apply_saved(db,results)
    from .face_status import for_video
    for item in results:item['face_backfill']=for_video(item)
    return results


def query_catalog(job: str, match: str | None) -> list[dict]:
    """List completed, source-current video results."""
    with read_database("20s") as db:
        # Full-library joins otherwise choose repeated scans on low row estimates.
        # These settings affect only this read-only catalog transaction.
        db.execute("SET LOCAL enable_nestloop=off")
        db.execute("SET LOCAL jit=off")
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


def search_configured() -> bool:
    """Keep additive search unavailable until its dedicated credential is installed."""
    return bool(os.environ.get('VIDEO_SUMMARY_BONSAI_URL') and
                os.environ.get('VIDEO_SUMMARY_IMMICH_API_URL') and
                os.environ.get('VIDEO_SUMMARY_IMMICH_KEY_FILE') and
                Path(os.environ['VIDEO_SUMMARY_IMMICH_KEY_FILE']).is_file())


def dispatch(target: str) -> tuple[HTTPStatus, dict]:
    """Match one documented endpoint and validate its query parameters."""
    try:
        url = urlsplit(target)
        pairs = parse_qsl(url.query, strict_parsing=True, max_num_fields=6, errors="strict")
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
        case "/v1/people" if set(params)=={'names'}:
            from .people_catalog import resolve
            try: rows=resolve(params['names'])
            except ValueError: return HTTPStatus.BAD_REQUEST, {'error':'invalid_people_request'}
        case "/v1/catalog" if 'people' in params:
            from .people_catalog import person_ids, select, SELECTION_SLOT, CatalogUnavailable
            if set(params)-{'people','limit','cursor','count_only','frames','bytes'}:
                return HTTPStatus.BAD_REQUEST, {'error':'invalid_people_catalog_request'}
            try:
                ids=person_ids(params['people']);limit=int(params.get('limit','3'))
                if not 1<=limit<=6 or params.get('count_only','false') not in ('true','false'):raise ValueError()
                frames=int(params.get('frames','300'));size=int(params.get('bytes',str(100*1024*1024)))
            except ValueError:return HTTPStatus.BAD_REQUEST, {'error':'invalid_people_catalog_request'}
            if not SELECTION_SLOT.acquire(blocking=False):
                return HTTPStatus.CONFLICT, {'error':'people_catalog_busy'}
            try:return HTTPStatus.OK, select(ids,limit,query_video,params.get('cursor'),
                    params.get('count_only')=='true',frames,size)
            except ValueError:return HTTPStatus.BAD_REQUEST, {'error':'invalid_people_catalog_request'}
            except CatalogUnavailable as error:
                return HTTPStatus.SERVICE_UNAVAILABLE, {'error':'people_catalog_unavailable',
                    'component':error.component,'error_type':error.error_type}
            finally:SELECTION_SLOT.release()
        case "/v1/catalog" if (
            set(params) <= {"job", "match"} and params.get("job", "all") in {"all", "library", "backfill"}
        ):
            rows = query_catalog(params.get("job", "all"), params.get("match"))
        case "/v1/photos" if set(params) == {"profile"} and params["profile"]:
            rows = completed_photos(params["profile"])["frame_photos"]
        case "/v1/query-registry" if set(params) <= {'query_id','revision','limit','offset','category'}:
            try:
                if 'query_id' in params:
                    if set(params)-{'query_id','revision'}: raise ValueError()
                    return HTTPStatus.OK, {'api_version':1, **query_registry.get_definition(
                        params['query_id'], int(params['revision']) if 'revision' in params else None)}
                if 'revision' in params: raise ValueError()
                rows=query_registry.registry_list(int(params.get('limit','50')),int(params.get('offset','0')),params.get('category'))
            except ValueError:
                return HTTPStatus.BAD_REQUEST, {'error':'invalid_registry_request'}
        case "/v1/search-schema" if not params:
            return HTTPStatus.OK, {'api_version':1,'fields':query_registry.FIELDS,'operators':query_registry.OPS,'contract':query_registry.CONTRACT,
                'search_configured':search_configured(),'providers':['immich_metadata','immich_smart'],
                'categories':['search','diagnosis'],'diagnosis':{
                    'profile':query_registry.diagnosis.PROFILE,'checks':query_registry.diagnosis.CHECKS,
                    'endpoint':'/v1/diagnosis','compiler_schema':query_registry.DIAGNOSIS_SCHEMA}}
        case "/healthz" | "/v1/videos" | "/v1/catalog" | "/v1/photos" | "/v1/people":
            return HTTPStatus.BAD_REQUEST, {"error": "invalid_request"}
        case _:
            return HTTPStatus.NOT_FOUND, {"error": "unknown_endpoint"}
    return HTTPStatus.OK, {"api_version": 1, "results": rows}


class Handler(BaseHTTPRequestHandler):
    """Serve the authenticated private API. Never log media identifiers."""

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

    def authorized(self) -> bool:
        bearer=getattr(self.server,'bearer',None)
        if bearer and self.path!='/healthz':
            if not hmac.compare_digest(self.headers.get('Authorization','').encode(),('Bearer '+bearer).encode()):
                self.write_json(HTTPStatus.UNAUTHORIZED,{'error':'unauthorized'})
                return False
        return True

    def do_GET(self) -> None:
        if not self.authorized(): return
        try:
            if urlsplit(self.path).path == '/v1/highlights':
                from .highlight_api import BusyError, export
                from .highlights import HighlightError
                try:
                    artifact=export(self.path,query_video)
                except (HighlightError,ValueError):
                    self.write_json(HTTPStatus.BAD_REQUEST,{'error':'invalid_highlight_request_or_evidence'})
                    return
                except BusyError:
                    self.write_json(HTTPStatus.CONFLICT,{'error':'highlight_render_busy'})
                    return
                self.send_response(HTTPStatus.OK)
                self.send_header('Content-Type',artifact.mime)
                self.send_header('Content-Disposition','attachment; filename="'+artifact.filename+'"')
                self.send_header('Cache-Control','no-store')
                self.send_header('X-Content-Type-Options','nosniff')
                self.send_header('Content-Length',str(len(artifact.body)))
                self.end_headers();self.wfile.write(artifact.body)
                return
            status,data=dispatch(self.path)
            self.write_json(status,data)
        except (BrokenPipeError,ConnectionResetError,TimeoutError):
            return
        except Exception as exc:
            LOGGER.warning('Saved video read failed (%s)',type(exc).__name__)
            self.write_json(HTTPStatus.SERVICE_UNAVAILABLE,{'error':'read_unavailable'})

    def do_POST(self) -> None:
        if not self.authorized(): return
        try:
            length=int(self.headers.get('Content-Length','0'))
            if not 0<length<=16384 or self.headers.get('Transfer-Encoding'):
                raise query_registry.InvalidQuery('invalid_request_size')
            if self.headers.get_content_type()!='application/json':
                raise query_registry.InvalidQuery('json_required')
            body=json.loads(self.rfile.read(length))
            if not isinstance(body,dict): raise query_registry.InvalidQuery('object_required')
            # Diagnosis replay needs no model/search credential. New natural-
            # language plans use the same compiler and registry as search.
            if self.path=='/v1/search' and not search_configured():
                self.write_json(HTTPStatus.SERVICE_UNAVAILABLE,{'error':'search_not_configured'});return
            if self.path=='/v1/search' and set(body)<={'query','limit','cursor'} and 'query' in body:
                saved=query_registry.register(body['query'])
                data=query_registry.execute(saved,saved['params'],body.get('limit',25),body.get('cursor'))
            elif self.path in ('/v1/query','/v1/diagnosis') and set(body)<={'query_id','revision','params','limit','cursor','artifact'} and {'query_id','params'}<=set(body):
                saved=query_registry.get_definition(body['query_id'],body.get('revision'))
                category=saved['definition'].get('category','search')
                if self.path=='/v1/diagnosis' and category!='diagnosis':
                    raise query_registry.InvalidQuery('diagnosis_category_required')
                if category=='search' and not search_configured():
                    self.write_json(HTTPStatus.SERVICE_UNAVAILABLE,{'error':'search_not_configured'});return
                data=query_registry.execute(saved,body['params'],body.get('limit',25),body.get('cursor'),body.get('artifact'))
            elif self.path=='/v1/diagnosis' and set(body)<={'query','artifact'} and 'query' in body:
                if not os.environ.get('VIDEO_SUMMARY_BONSAI_URL'):
                    self.write_json(HTTPStatus.SERVICE_UNAVAILABLE,{'error':'diagnosis_compiler_not_configured'});return
                query_registry.diagnosis.validate_artifact(body.get('artifact'))
                saved=query_registry.register(body['query'],category='diagnosis')
                data=query_registry.execute(saved,saved['params'],artifact=body.get('artifact'))
            elif self.path=='/v1/query-registry' and set(body)<={'query','query_id','expected_revision','category'} and 'query' in body:
                if ('query_id' in body)!=('expected_revision' in body):
                    raise query_registry.InvalidQuery('update_requires_expected_revision')
                category=body.get('category','search')
                if category not in ('search','diagnosis'):raise query_registry.InvalidQuery('unknown_query_category')
                if (category=='search' and not search_configured()) or (category=='diagnosis' and not os.environ.get('VIDEO_SUMMARY_BONSAI_URL')):
                    self.write_json(HTTPStatus.SERVICE_UNAVAILABLE,{'error':'query_compiler_not_configured'});return
                data={'api_version':1,**query_registry.register(body['query'],body.get('query_id'),body.get('expected_revision'),category)}
            else:raise query_registry.InvalidQuery('invalid_search_request')
            self.write_json(HTTPStatus.OK,data)
        except query_registry.RevisionConflict:
            self.write_json(HTTPStatus.CONFLICT,{'error':'query_revision_conflict'})
        except (ValueError,KeyError,TypeError):
            self.write_json(HTTPStatus.BAD_REQUEST,{'error':'invalid_search_request'})
        except TimeoutError:
            LOGGER.warning('Saved video search upstream timed out')
            self.write_json(HTTPStatus.SERVICE_UNAVAILABLE,{'error':'search_unavailable'})
        except (BrokenPipeError,ConnectionResetError):
            return
        except Exception as exc:
            LOGGER.warning('Saved video search failed (%s)',type(exc).__name__)
            self.write_json(HTTPStatus.SERVICE_UNAVAILABLE,{'error':'search_unavailable'})


class LocalServer(HTTPServer):
    """Unix transport test harness; production serves authenticated Kubernetes TCP."""

    address_family = socket.AF_UNIX


def main() -> None:
    """Serve only the authenticated Kubernetes listener; deploy through PR/Flux."""
    if os.environ.get('VIDEO_SUMMARY_LISTEN')!='0.0.0.0:8080':
        raise SystemExit('Deploy through the Kubernetes GitOps release; host socket serving is retired.')
    bearer=Path(os.environ['VIDEO_SUMMARY_TOKEN_FILE']).read_text().strip()
    if len(bearer)<32:
        raise SystemExit('A strong consumer token is required')
    with ThreadingHTTPServer(('0.0.0.0',8080),Handler) as server:
        server.bearer=bearer
        server.serve_forever()


if __name__ == "__main__":
    main()
