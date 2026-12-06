"""Validated Immich v3.4.2 templates; no SQL, executable code or caller URLs."""
from datetime import datetime
import json
import math
import os
from pathlib import Path
import re
import urllib.request
from uuid import UUID

# Keep the public subset explicit. Private filesystem paths are not search fields.
FIELDS = {
    **dict.fromkeys(('originalFileName', 'description'), 'pattern'),
    **dict.fromkeys(('city', 'state', 'country', 'make', 'model', 'lensModel'), 'string'),
    **dict.fromkeys(('takenAt', 'createdAt', 'updatedAt'), 'date'),
    **dict.fromkeys(('isFavorite', 'isOffline', 'isEncoded', 'hasPeople', 'hasTags', 'hasAlbums'), 'boolean'),
    **dict.fromkeys(('fileSizeInBytes', 'rating'), 'number'),
    **dict.fromkeys(('personIds', 'tagIds', 'albumIds'), 'ids'),
    'id': 'id', 'ocr': 'similarity', 'visibility': 'visibility',
}
OPS = {
    'pattern': ('eq', 'ne', 'in', 'notIn', 'like', 'notLike', 'startsWith', 'endsWith'),
    'string': ('eq', 'ne', 'in', 'notIn'),
    'date': ('eq', 'ne', 'gt', 'gte', 'lt', 'lte'),
    'boolean': ('eq',), 'number': ('eq', 'ne', 'gt', 'gte', 'lt', 'lte'),
    'ids': ('any', 'all', 'none'), 'id': ('eq', 'ne'),
    'similarity': ('matches',), 'visibility': ('eq', 'ne', 'in', 'notIn'),
}


def bind_filter(template: dict, params: dict) -> tuple[dict, set[str]]:
    """Bind values structurally and validate every field/operator/type before HTTP."""
    used = set()

    def branch(value: dict, allow_or: bool) -> dict:
        if not isinstance(value, dict) or len(value) > 24:
            raise ValueError('invalid_filter')
        result = {}
        for field, clause in value.items():
            if field == 'or' and allow_or:
                if not isinstance(clause, list) or not 1 <= len(clause) <= 8:
                    raise ValueError('invalid_or')
                result[field] = [branch(item, False) for item in clause]
                if any(not item for item in result[field]):
                    raise ValueError('empty_or_branch')
                continue
            if field not in FIELDS or not isinstance(clause, dict) or not clause:
                raise ValueError('unknown_filter_field')
            kind = FIELDS[field]
            result[field] = {}
            for op, placeholder in clause.items():
                if op not in OPS[kind] or not isinstance(placeholder, str) or not re.fullmatch(r'\$[a-z][a-z0-9_]{0,31}', placeholder):
                    raise ValueError('invalid_filter_operator_or_binding')
                name = placeholder[1:]
                if name not in params:
                    raise ValueError('missing_parameter')
                used.add(name)
                bound = params[name]
                array = op in ('in', 'notIn', 'any', 'all', 'none')
                if array and (not isinstance(bound, list) or not 1 <= len(bound) <= 50):
                    raise ValueError('array_parameter_required')
                for item in bound if array else [bound]:
                    if item is None and op in ('eq','ne') and field in ('city','state','country','make','model','lensModel','description','rating'):
                        continue
                    if kind == 'boolean':
                        valid = type(item) is bool
                    elif kind == 'number':
                        valid = type(item) in (int, float) and math.isfinite(item)
                    else:
                        valid = isinstance(item, str) and 0 < len(item) <= 1024
                    if not valid:
                        raise ValueError('invalid_filter_value')
                    if kind in ('ids', 'id') and (UUID(item).version != 4 or str(UUID(item)) != item.lower()):
                        raise ValueError('uuid4_required')
                    if kind == 'date' and (not re.fullmatch(r'\d{4}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])T(?:[01]\d|2[0-3]):[0-5]\d(?::[0-5]\d(?:\.\d+)?)?(?:Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)',item) or datetime.fromisoformat(item.replace('Z', '+00:00')).tzinfo is None):
                        raise ValueError('absolute_datetime_required')
                    if kind == 'visibility' and item not in ('timeline', 'archive', 'hidden'):
                        raise ValueError('invalid_visibility')
                if op in ('like', 'notLike', 'startsWith', 'endsWith'):
                    # Native ILIKE accepts SQL wildcards. Public parameters are literal text.
                    bound = bound.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
                result[field][op] = bound
        return result

    result = branch(template, True)
    return result, used


def request_body(definition: dict, params: dict, limit: int, cursor: str | None = None) -> dict:
    """Build only a video search, excluding trashed assets by fixed policy."""
    filters, used = bind_filter(definition['filter'], params)
    body = {'filter': {'type': {'eq': 'VIDEO'}, 'trashedAt': {'eq': None}, **filters},
            'size': limit, 'withExif': True}
    if definition['provider'] == 'immich_smart':
        key = definition['semantic_parameter']
        if key not in params or not isinstance(params[key], str) or not params[key].strip():
            raise ValueError('semantic_parameter_required')
        used.add(key)
        body['query'] = params[key]
        if cursor:
            raise ValueError('smart_search_has_no_cursor')
    else:
        if definition['semantic_parameter']:
            raise ValueError('metadata_has_no_semantic_parameter')
        body['orderBy'] = {'field': 'fileCreatedAt', 'direction': 'desc'}
        if cursor:
            body['cursor'] = cursor
    if used != set(params):
        raise ValueError('parameter_usage_mismatch')
    return body


def search(definition: dict, params: dict, limit: int, cursor: str | None = None) -> dict:
    """Call a fixed endpoint with a dedicated read-only key; return native evidence."""
    body = request_body(definition, params, limit, cursor)
    provider = definition['provider']
    suffix = 'metadata' if provider == 'immich_metadata' else 'smart'
    base = os.environ['VIDEO_SUMMARY_IMMICH_API_URL'].rstrip('/')
    key = Path(os.environ['VIDEO_SUMMARY_IMMICH_KEY_FILE']).read_text().strip()
    req = urllib.request.Request(base + '/search/' + suffix, data=json.dumps(body).encode(),
        headers={'x-api-key': key, 'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=45) as response:
        raw = response.read(8 * 1024 * 1024 + 1)
    if len(raw) > 8 * 1024 * 1024:
        raise ValueError('native_response_too_large')
    assets = json.loads(raw)['assets']
    results = []
    for item in assets['items']:
        if item['type'] != 'VIDEO':
            raise ValueError('native_video_scope_violation')
        results.append({'asset': item['id'], 'filename': item['originalFileName'],
            'immich_url': 'https://immich.app.home.panderosystems.com/photos/' + item['id'],
            'file_created_at': item.get('fileCreatedAt'), 'duration': item.get('duration'),
            'is_offline': item.get('isOffline'), 'is_archived': item.get('isArchived'),
            'exif': item.get('exifInfo'),
            'provenance': {'provider': provider, 'authority': 'current Immich account-visible asset metadata'},
            'saved_summary': {'availability': 'not_checked', 'lookup': '/v1/videos?video=' + item['id']}})
    return {'results': results, 'next_cursor': assets.get('nextCursor') if suffix == 'metadata' else None,
            'result_count': len(results), 'bounded_top_k': suffix == 'smart',
            'execution_model_calls': 'Immich text embedding on cache miss' if suffix == 'smart' else 'none'}
