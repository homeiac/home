#!/usr/bin/env python3
"""Photo/video summary enricher for the knowledge index (issue #212, OpenSpec change add-media-summaries-enricher).

Usage:
  media_summary.py run --index DIR --library DIR --endpoint URL --model NAME --enricher ID
                       [--limit N] [--batch-size 50] [--parallel 1] [--frames 8] [--min-free-mib 3000] [--dry-run]

  --index      knowledge-index dataset mount (reads knowledge.duckdb, writes summaries/<enricher>/<batch>.parquet)
  --library    photos library root, read-only: the folder that holds "Google Photos/" (<dataset>/library)
  --endpoint   OpenAI-compatible server on the home network, e.g. http://<gpu-vm>:11434 (Ollama) or a llama.cpp server
  --enricher   id of this model+prompt combination, e.g. qwen25vl-3b-p1 (bump it to re-summarize with a new model/prompt)
  --api ollama       use Ollama native /api/chat (recommended with Ollama: honors think:false; --num-ctx sets the context)
  --extra-json JSON  extra chat-request fields, e.g. '{"think": false}' (thinking models: 10x slower and wasteful otherwise)
  --dry-run    summarize --limit files, print them, write nothing (the "sample" mode)
  --prom FILE  publish live stage / Ollama timings for node-exporter (ignored in sample mode)
  --min-free-mib  refuse to start when the GPU has less free memory (nvidia-smi); 0 disables; --smi-cmd overrides the binary

Queue: SELECT ... FROM gphotos_to_summarize(<enricher>): media with no `ok` row for their current bytes (errors are retried).
Photo: one image (long edge 1024). Video: --frames frames across the clip + audio transcript (faster-whisper, if installed).
Reads media read-only, writes summaries below <index>/summaries and optional telemetry to --prom,
sends nothing outside the given endpoint. Telemetry never contains media paths or contents.
"""
import argparse
import base64
import datetime
import fcntl
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import urllib.request
from collections import deque
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from copy import copy
from contextlib import nullcontext
from functools import partial

import duckdb
from pipeline_metrics import PipelineMetrics
from summary_cache import SummaryCache

VIDEO_EXTS = {"mp4", "mov", "3gp", "avi", "mpg", "m4v"}
SCHEMA = ("source VARCHAR, path VARCHAR, size_bytes BIGINT, enricher VARCHAR, model VARCHAR, prompt_version VARCHAR, "
          "summary VARCHAR, tags VARCHAR[], frames_sampled INTEGER, duration_s DOUBLE, status VARCHAR, error VARCHAR, "
          "created_at TIMESTAMP")
PROMPT_VERSION = "p1"


def free_gpu_mib(smi_cmd):
    """Free GPU memory in MiB (minimum over GPUs), or None when nvidia-smi is unavailable."""
    try:
        out = subprocess.run([smi_cmd, "--query-gpu=memory.free", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=20, check=True).stdout
        return min(int(x) for x in out.split())
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def _ffmpeg(args, timeout=120):
    return subprocess.run(["ffmpeg", "-v", "error", "-nostdin"] + args, capture_output=True, timeout=timeout)


def jpeg_frame(path, t=None, edge=1024, threads=0):
    """One JPEG (long edge <= 1024) from an image or from second `t` of a video; raises RuntimeError when undecodable."""
    if t is None and os.path.splitext(path)[1].lower() in {'.heic', '.heif', '.hif'}:
        import io
        from PIL import Image, ImageOps
        from pillow_heif import register_heif_opener

        register_heif_opener()
        with Image.open(path) as source:
            image = ImageOps.exif_transpose(source)
            image.thumbnail((edge, edge), Image.Resampling.LANCZOS)
            result = io.BytesIO()
            image.convert('RGB').save(result, 'JPEG', quality=88)
            return result.getvalue()
    scale = "scale='if(gt(iw,ih),min(%d,iw),-2)':'if(gt(iw,ih),-2,min(%d,ih))'" % (edge, edge)
    pre = ["-ss", "%.2f" % t] if t is not None else []
    decode = ['-threads', str(threads), '-filter_threads', '1', '-filter_complex_threads', '1'] if threads and t is not None else []
    encode = ['-threads', '1'] if decode else []
    r = _ffmpeg(decode + pre + ["-i", path, "-vf", scale, "-frames:v", "1"] + encode + ["-f", "image2pipe", "-vcodec", "mjpeg", "-"])
    if r.returncode != 0 or not r.stdout:
        raise RuntimeError("cannot decode %s: %s" % (os.path.basename(path), " ".join(r.stderr.decode(errors="replace").split())[:200]))
    return r.stdout


def video_preview(raw, edge):
    """Use the same JPEG resize as the matched trials, preserving 1024 previews."""
    if edge == 1024:
        return raw
    import io
    from PIL import Image
    with Image.open(io.BytesIO(raw)) as image:
        image.thumbnail((edge, edge))
        result = io.BytesIO()
        image.save(result, format='JPEG', quality=88)
        return result.getvalue()


def video_duration(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", path],
                       capture_output=True, text=True, timeout=60)
    try:
        return float(r.stdout.strip())
    except ValueError:
        raise RuntimeError("cannot read duration of %s" % os.path.basename(path))


def transcript(path):
    """Speech transcript via faster-whisper when installed and the video has audio; '' otherwise."""
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        return ""
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0", path],
                       capture_output=True, text=True, timeout=60)
    if not r.stdout.strip():
        return ""
    model = WhisperModel(os.environ.get("KI_WHISPER_MODEL", "small"), compute_type="int8")
    segs, _ = model.transcribe(path)
    return " ".join(s.text.strip() for s in segs)[:4000]


def build_prompt(row, is_video, nframes, speech):
    ctx = []
    if row["taken_ts"]:
        ctx.append("taken " + datetime.datetime.fromtimestamp(row["taken_ts"], datetime.timezone.utc).strftime("%Y-%m-%d"))
    if row["album"]:
        ctx.append("album '%s'" % row["album"])
    if row["has_geo"]:
        ctx.append("it has GPS location")
    if row["people"]:
        ctx.append("people tagged: " + ", ".join(row["people"]))
    what = ("%d frames sampled evenly across a video clip" % nframes) if is_video else "a photo"
    p = ["You are given %s. Context: %s." % (what, "; ".join(ctx) or "none"),
         "Describe what is happening: who or what is shown, the setting, the activity" + (", and how it changes over the clip" if is_video else "") + ".",
         "Be factual; say 'unclear' instead of guessing."]
    if speech:
        p.append("Audio transcript: " + speech)
    p.append('Answer ONLY with JSON: {"summary": "<2-3 sentences>", "tags": ["<up to 8 short keywords>"]}')
    return "\n".join(p)


def video_positions(duration, frames, *, end_weighted=False):
    """Keep early/late evidence in four-frame mode; otherwise sample uniformly."""
    if frames == 4 and end_weighted:
        return [duration * fraction for fraction in (.0625, .3125, .6875, .9375)]
    return [duration * (i + .5) / frames for i in range(frames)]


def story_prompt(row, duration, positions, speech=''):
    """Preserve a moment's observable story without invented connections."""
    hints = {k: row.get(k) for k in ('album', 'people', 'description') if row.get(k)}
    if row.get('taken_ts'):
        hints['date'] = datetime.datetime.fromtimestamp(row['taken_ts'], datetime.timezone.utc).strftime('%Y-%m-%d')
    context = json.dumps(hints, ensure_ascii=False)[:2000]
    prompt = ('These chronological frames sample a ' + str(round(duration, 1)) + ' second video at seconds '
              + ', '.join(str(round(t, 1)) for t in positions) + '. '
              'Tell the small story of the clip: the main subject, setting, activity, and meaningful change '
              'from beginning to end when the frames support one. If there is no clear change, describe the scene. '
              'Keep distinctive visible details useful for remembering this moment. Do not invent actions between '
              'frames, dialogue, names, relationships, emotions or events. Metadata is a hint, not visual proof. '
              'Omit uncertain incidental details. Context: ' + context + '. ')
    if speech:
        prompt += 'Audio transcript (may contain errors): ' + speech[:2000] + '. '
    return prompt + 'Return only JSON: {"summary":"2-3 concise sentences","tags":["up to 6 useful keywords"]}.'



def parse_answer(text):
    """Extract {"summary","tags"} from a model reply (tolerates code fences / chatter around the JSON)."""
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("no JSON in model reply")
    d = json.loads(m.group(0))
    summary = str(d.get("summary", "")).strip()
    if not summary:
        raise ValueError("empty summary")
    tags = [str(t).strip() for t in (d.get("tags") or []) if str(t).strip()][:8]
    return summary, tags


def ask_model(endpoint, model, prompt, jpegs, timeout=600, extra=None, api="openai", num_ctx=8192, keep_alive="30m", metrics=None, kind="photo", headers=None, images_first=False):
    """One chat request with all images. api="ollama" uses Ollama's native /api/chat: it honors `think: false`
    (the OpenAI-compatible /v1 endpoint did not on 2026-11-16: reasoning models then spent ~500 hidden tokens, 18-45 s/item instead of ~2-5 s)."""
    b64 = [base64.b64encode(j).decode() for j in jpegs]
    if api == "ollama":
        body = {"model": model, "stream": False, "keep_alive": keep_alive, "options": {"num_ctx": num_ctx, "temperature": 0.2},
                "messages": [{"role": "user", "content": prompt, "images": b64}]}
        if images_first:
            # Give independent questions about the same images a common visual prefix.
            body["messages"] = [{"role": "user", "content": "", "images": b64},
                                {"role": "user", "content": prompt}]
        body.update(extra or {})
        url = endpoint.rstrip("/") + "/api/chat"
    else:
        content = [{"type": "text", "text": prompt}] + [{"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + x}} for x in b64]
        if images_first:
            content = content[1:] + content[:1]
        body = {"model": model, "messages": [{"role": "user", "content": content}], "temperature": 0.2, **(extra or {})}
        url = endpoint.rstrip("/") + "/v1/chat/completions"
    req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json", **(headers or {})})
    mac_frames = metrics.mac_request(jpegs) if endpoint == MAC_ENDPOINT and metrics is not None else None
    started = time.monotonic()
    backend = "metal" if endpoint == MAC_ENDPOINT else "primary"
    tracking = metrics.backend_request(backend) if metrics is not None else nullcontext()
    with tracking, urllib.request.urlopen(req, timeout=timeout) as resp:
        out = json.load(resp)
    if mac_frames is not None:
        metrics.mac_response(mac_frames, kind, time.monotonic() - started, out)
    if api == "ollama" and metrics is not None:
        metrics.ollama(out, kind)
    return out["message"]["content"] if api == "ollama" else out["choices"][0]["message"]["content"]


def summarize(row, library, a, metrics=None, cache=None):
    """Keep concurrent RAW aliases on one inference and checkpoint before Parquet flush."""
    if row["ext"].lower() != "cr2" or cache is None:
        return _summarize(row, library, a, metrics, cache)
    import canon_raw
    try:
        original = canon_raw.original_path(library, row["path"], row["size_bytes"])
        fingerprint = canon_raw.sha256(original)
    except (OSError, ValueError):
        # Standard per-item error handling below records a missing or changed original.
        return _summarize(row, library, a, metrics, cache)
    with cache.raw_lock(fingerprint):
        return _summarize(row, library, a, metrics, cache, fingerprint)


def _summarize(row, library, a, metrics=None, cache=None, fingerprint=None):
    base = {"source": "gphotos", "path": row["path"], "size_bytes": row["size_bytes"], "enricher": a.enricher, "model": a.model,
            "prompt_version": PROMPT_VERSION, "summary": None, "tags": None, "frames_sampled": None, "duration_s": None,
            "status": "error", "error": None, "inference_backend": getattr(a, "backend", "primary")}
    ap = os.path.join(library, row["path"])
    metrics = metrics or PipelineMetrics(None, a.enricher)
    kind = "video" if row["ext"] in VIDEO_EXTS else "photo"
    try:
        with metrics.measure("decode", kind):
            if kind == "video":
                dur = video_duration(ap)
                n = max(1, min(a.frames, int(dur) or 1))
                positions = video_positions(dur, n, end_weighted=a.frames == 4)
                decode_options = {'threads': a.video_decode_threads} if getattr(a, 'video_decode_threads', 0) else {}
                jpegs = [video_preview(jpeg_frame(ap, t, **decode_options), getattr(a, 'video_edge', 1024)) for t in positions]
            elif row["ext"].lower() == "cr2":
                import canon_raw
                original = canon_raw.original_path(library, row["path"], row["size_bytes"])
                asset = canon_raw.lookup(row["path"], row["size_bytes"])
                if asset.get("skip"):
                    base.update(status="excluded", error=asset["skip"])
                    metrics.item(kind, "excluded")
                    return base
                existing = canon_raw.saved_caption(asset, original, fingerprint)
                if not existing and fingerprint:
                    existing = cache.raw_caption(a.enricher, fingerprint)
                    if not existing:
                        existing = canon_raw.match_catalog(a.index, library, row, a.enricher, fingerprint)
                if existing:
                    summary, tags, model = existing
                    base.update(summary=summary, tags=tags, status="ok", model=model,
                                prompt_version="saved-caption", inference_backend="reuse")
                    if fingerprint and model != 'immich-description':
                        cache.remember_raw(a.enricher, fingerprint, summary, tags, model)
                    metrics.item(kind, "ok")
                    return base
                image, _ = canon_raw.frame(original, asset.get("preview"))
                jpegs = [image]
            else:
                jpegs = [jpeg_frame(ap)]
        speech = ""
        if kind == "video":
            with metrics.measure("transcribe", kind):
                speech = transcript(ap)
            base.update(frames_sampled=n, duration_s=dur)
        with metrics.measure("prompt", kind):
            story = kind == 'video' and getattr(a, 'video_prompt', 'baseline') == 'story'
            prompt = story_prompt(row, dur, positions, speech) if story else build_prompt(row, kind == "video", len(jpegs), speech)
            if story:
                base['prompt_version'] = 'video-story-v1'
        extra = dict(a.extra)
        video_tokens = getattr(a, 'video_tokens', 384)
        if kind == 'video':
            if a.api == 'ollama':
                extra['options'] = {**extra.get('options', {}), 'num_predict': video_tokens}
            else:
                extra['max_tokens'] = video_tokens
        cache_key = SummaryCache.key(prompt, jpegs, {
            "endpoint": a.endpoint, "enricher": a.enricher, "model": a.model,
            "prompt_version": base['prompt_version'], "api": a.api, "num_ctx": a.num_ctx, "extra": extra,
        }) if cache is not None else None
        cached = cache.get(cache_key) if cache is not None else None
        if cached is None:
            base["_model_failure"] = True
            with metrics.measure("inference", kind):
                answer = ask_model(a.endpoint, a.model, prompt, jpegs, extra=extra, api=a.api,
                                   num_ctx=a.num_ctx, metrics=metrics, kind=kind, timeout=getattr(a, "request_timeout", 600),
                                   headers=getattr(a, "model_headers", None))
            with metrics.measure("parse", kind):
                summary, tags = parse_answer(answer)
            base.pop("_model_failure", None)
            if cache is not None:
                cache.put(cache_key, summary, tags)
        else:
            summary, tags = cached
            metrics.cache_hit(kind)
            base["inference_backend"] = "cache"
        if fingerprint:
            cache.remember_raw(a.enricher, fingerprint, summary, tags, a.model)
        base.update(summary=summary, tags=tags, status="ok")
    except Exception as exc:  # one bad file must not stop the run
        base["error"] = ("%s: %s" % (type(exc).__name__, exc))[:500]
    metrics.item(kind, base["status"])
    return base


def write_batch(rows, out_dir, enricher):
    d = os.path.join(out_dir, "summaries", enricher)
    os.makedirs(d, exist_ok=True)
    target = os.path.join(d, "b%s-%04d.parquet" % (datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%S%f"), len(os.listdir(d))))
    tmp = target + ".tmp"
    now = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
    con = duckdb.connect()
    con.execute("CREATE TABLE t (%s)" % SCHEMA)
    cols = ["source", "path", "size_bytes", "enricher", "model", "prompt_version", "summary", "tags", "frames_sampled",
            "duration_s", "status", "error"]
    con.executemany("INSERT INTO t VALUES (%s)" % ",".join("?" * 13), [tuple(r[c] for c in cols) + (now,) for r in rows])
    con.execute("COPY t TO '%s' (FORMAT parquet, COMPRESSION zstd)" % tmp.replace("'", "''"))
    os.replace(tmp, target)
    return target


def queue(index, enricher, limit, seen=(), metrics=None, *, photos_first=False, unavailable=()):
    """Select pending work while skipping paths already attempted in this run."""
    priority = "coalesce(list_contains(?, lower(ext)), false), " if photos_first else ""
    params = [enricher, sorted(VIDEO_EXTS), limit + len(seen)] if photos_first else [enricher, limit + len(seen)]
    manifest = os.environ.get('KI_SUMMARY_PRIORITY_MANIFEST')
    if manifest:
        with open(manifest, encoding='utf-8') as stream:
            items = json.load(stream)
        if not isinstance(items, list) or len(items) > 1000:
            raise ValueError('Expected at most 1000 repair items')
        paths = [item['path'] for item in items]
        if any(not isinstance(path, str) for path in paths):
            raise ValueError('Repair paths must be strings')
        priority = 'list_contains(?, path) DESC, ' + priority
        params.insert(1, paths)
    # A separate recovery run can own an exact source revision until its lease expires.
    reservation = Path(index, '_caption_reservations.json')
    omitted = list(unavailable)
    available = ""
    if reservation.exists():
        claims = json.loads(reservation.read_text())
        if claims["expires"] > time.time() and claims["items"]:
            omitted.extend(claims["items"])
    if omitted:
        available = ("WHERE NOT EXISTS (SELECT 1 FROM unnest(?::STRUCT(path VARCHAR, size_bytes BIGINT)[]) "
                     "AS claims(item) WHERE item.path=q.path AND item.size_bytes=q.size_bytes) ")
        params.insert(1, omitted)
    with duckdb.connect(os.path.join(index, "knowledge.duckdb"), read_only=True) as con:
        cur = con.execute("SELECT *, count(*) OVER () AS pending_count FROM gphotos_to_summarize(?) AS q "
                          f"{available}ORDER BY {priority}taken_ts DESC NULLS LAST, path LIMIT ?", params)
        names = [column[0] for column in cur.description[:-1]]
        rows = cur.fetchall()
    if metrics is not None:
        metrics.queue_size(rows[0][-1] if rows else 0)
    return [r for r in (dict(zip(names, row[:-1])) for row in rows) if r["path"] not in seen][:limit]


MAC_ENDPOINT = "http://127.0.0.1:19476"


def mac_headers():
    with open("/opt/knowledge-index/mac-bonsai.key", encoding="ascii") as file:
        return {"Authorization": "Bearer " + file.read().strip()}


def mac_route(args):
    """Discover the authenticated Mac server's Git-configured request limit."""
    if not getattr(args, "mac_assist", False) or args.model != "bonsai-27b" or args.dry_run:
        return 0, None
    try:
        headers = mac_headers()
        probe = urllib.request.Request(MAC_ENDPOINT + "/v1/models", headers=headers)
        with urllib.request.urlopen(probe, timeout=1) as response:
            models = json.load(response)["data"]
        for model in models:
            if model["id"] == "bonsai-27b-metal":
                for tag in model["tags"]:
                    match = re.fullmatch(r"backfill-parallel=([1-9]|1[0-9]|20)", tag)
                    if match:
                        return int(match[1]), headers
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return 0, None


def split_batch(rows, primary_slots, mac_slots, primary, metal, *, refill=None, prefer_photos=False, mac_video_slots=None):
    """Keep slots fed across queue reads. Retry interrupted Mac work on the RTX."""
    pending = deque(rows)
    retry = deque()
    disabled = False
    with ThreadPoolExecutor(max_workers=primary_slots + mac_slots) as pool:
        active = {}

        def submit(backend):
            nonlocal refill
            if backend == "metal" and disabled:
                return
            if not pending and not retry and refill is not None and not disabled:
                pending.extend(refill())
                if not pending:
                    refill = None
            candidates = retry if backend == "primary" and retry else pending
            if candidates:
                video_full = backend == 'metal' and mac_video_slots is not None and sum(
                    b == 'metal' and r['ext'] in VIDEO_EXTS for b, r in active.values()) >= mac_video_slots
                if backend == "metal" and (prefer_photos or video_full):
                    # Long visual prompts take substantially longer on the Mac.
                    photo = next((i for i, row in enumerate(candidates) if row["ext"] not in VIDEO_EXTS), None)
                    if video_full and photo is None:
                        return
                    photo = photo if photo is not None else 0
                    row = candidates[photo]
                    del candidates[photo]
                else:
                    row = candidates.popleft()
                task = metal if backend == "metal" else primary
                active[pool.submit(task, row)] = (backend, row)

        for backend, count in (("primary", primary_slots), ("metal", mac_slots)):
            for _ in range(count):
                submit(backend)
        while active:
            completed, _ = wait(active, return_when=FIRST_COMPLETED)
            for future in completed:
                backend, row = active.pop(future)
                result = future.result()
                if backend == "metal" and result["status"] != "ok" and result.get("_model_failure"):
                    disabled = True
                    retry.append(row)
                    submit(backend)
                else:
                    submit(backend)
                    yield row, result
            # Primary slots may already have drained when a late Mac request fails.
            primary_active = sum(backend == "primary" for backend, _ in active.values())
            for _ in range(min(len(retry), primary_slots - primary_active)):
                submit("primary")
            # A later page may bring photos while the single video slot is busy.
            for _ in range(mac_slots - sum(backend == 'metal' for backend, _ in active.values())):
                submit('metal')


def persist(batch, args, metrics, seen):
    """Only the host writes Parquet and advances durable counters."""
    with metrics.measure("write"):
        write_batch([result for _, result in batch], args.index, args.enricher)
    for row, result in batch:
        kind = "video" if row["ext"] in VIDEO_EXTS else "photo"
        metrics.item(kind, result["status"], persisted=True, backend=result.get("inference_backend", "primary"))
        if kind == 'video' and result['status'] == 'ok':
            metrics.video_saved(result.get('duration_s') or 0, result.get('inference_backend', 'primary'))
        if result["status"] == "ok":
            seen.discard(row["path"])


class DispatchPolicy:
    """Poll the deployed Git policy and retain the last valid settings during outages."""

    def __init__(self, args):
        self.current = (getattr(args, "dispatch_mode", "continuous"),
                        getattr(args, "dispatch_size", 0),
                        getattr(args, "mac_routing", "photo-first"))
        self.url = os.environ.get("KI_GPU_DISPATCH_POLICY_URL") if not args.dry_run else None
        self.ref = os.environ.get("KI_GPU_DISPATCH_GIT_REF")
        self.local_policy = os.environ.get("KI_GPU_DISPATCH_POLICY_FILE") if not args.dry_run else None
        self.revision = None
        self.queue_order = "newest"
        self.next_poll = 0

    def poll(self):
        now = time.monotonic()
        if self.local_policy and now >= self.next_poll:
            self.next_poll = now + 30
            try:
                with open(self.local_policy, encoding="utf-8") as stream:
                    policy = json.load(stream)
                mode, size, routing, order = (policy[k] for k in ("mode", "page_size", "mac_routing", "queue_order"))
                if (mode not in ("batch", "continuous") or type(size) is not int or not 0 <= size <= 512
                        or routing not in ("fifo", "photo-first") or order not in ("newest", "photos-first")):
                    raise ValueError("Invalid applied dispatch policy")
                self.current, self.queue_order = (mode, size, routing), order
            except (OSError, ValueError, KeyError, TypeError):
                print("WARN: keeping the last valid applied dispatch policy", file=sys.stderr)
        if not self.local_policy and self.url and self.ref and now >= self.next_poll:
            self.next_poll = now + 30
            try:
                result = subprocess.check_output(
                    ["git", "ls-remote", "--exit-code", "https://github.com/homeiac/home.git", self.ref],
                    timeout=3, stderr=subprocess.DEVNULL, text=True,
                )
                revision, _ = result.strip().split("\t")
                if not re.fullmatch(r"[0-9a-f]{40}", revision):
                    raise ValueError("Invalid Git dispatch revision")
                if revision == self.revision:
                    return self.current
                with urllib.request.urlopen(self.url.format(revision=revision), timeout=2) as response:
                    policy = json.load(response)
                mode, size, routing = policy["mode"], policy["page_size"], policy["mac_routing"]
                order = policy.get("queue_order", "newest")
                if (mode not in ("batch", "continuous") or type(size) is not int or not 0 <= size <= 512
                        or routing not in ("fifo", "photo-first") or order not in ("newest", "photos-first")):
                    raise ValueError("Invalid Git dispatch policy")
                self.current = mode, size, routing
                self.queue_order = order
                self.revision = revision
            except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
                print("WARN: keeping the last valid Git dispatch policy", file=sys.stderr)
        return self.current


def run(a):
    if a.min_free_mib > 0:
        free = free_gpu_mib(a.smi_cmd)
        if free is None:
            print("WARN: cannot read GPU memory (%s unavailable); continuing" % a.smi_cmd, file=sys.stderr)
        elif free < a.min_free_mib:
            print("not starting: free GPU memory %d MiB < %d MiB (Frigate needs it)" % (free, a.min_free_mib), file=sys.stderr)
            return 3
    done = errors = 0
    t0 = time.time()
    remaining = a.limit
    policy = DispatchPolicy(a)
    seen = set()
    cache_context = nullcontext(None) if a.dry_run else SummaryCache(os.path.join(a.index, "summary-cache.sqlite3"))
    with cache_context as cache, PipelineMetrics(None if a.dry_run else getattr(a, "prom", None), a.enricher) as metrics:
        import canon_raw
        duplicates = canon_raw.album_copies(a.index, a.library, cache)
        primary = partial(summarize, library=a.library, a=a, metrics=metrics, cache=cache)
        metal_args = copy(a)
        metal_args.model = "bonsai-27b-metal"
        metal_args.endpoint = MAC_ENDPOINT
        metal_args.api = "openai"
        metal_args.extra = {"max_tokens": 384, "chat_template_kwargs": {"enable_thinking": False}}
        metal_args.backend = "metal"
        metal_args.request_timeout = 180
        metal = partial(summarize, library=a.library, a=metal_args, metrics=metrics, cache=cache)
        while remaining > 0:
            settings = policy.poll()
            queue_order = policy.queue_order
            dispatch_mode, dispatch_size, mac_routing = settings
            metrics.dispatch_policy(*settings, queue_order=queue_order)
            mac_slots, metal_args.model_headers = mac_route(a)
            mac_video_limit = getattr(a, 'mac_video_parallel', None)
            metrics.mac_capacity(mac_slots, min(mac_slots, mac_video_limit) if mac_video_limit else mac_slots)
            fetch_size = a.batch_size
            if mac_slots:
                fetch_size = dispatch_size or max(a.batch_size, 4 * (a.parallel + mac_slots))
            def fetch():
                nonlocal remaining
                if remaining <= 0:
                    return []
                with metrics.measure("queue"):
                    unavailable = ()
                    if Path("/usr/sbin/qm").is_file():
                        import canon_raw
                        try:
                            unavailable = canon_raw.unavailable(int(time.time()) // 300)
                        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
                            # The exact asset lookup still checks eligibility before inference.
                            pass
                    rows = queue(a.index, a.enricher, min(fetch_size, remaining), seen, metrics,
                                 photos_first=queue_order == "photos-first", unavailable=[*duplicates, *unavailable])
                seen.update(r["path"] for r in rows)
                remaining -= len(rows)
                return rows

            rows = fetch()
            if not rows:
                break
            previous_errors = errors
            batch = []
            # Keep the existing single-write cadence while refilling slots independently.
            def refill():
                # Finish outstanding requests before activating a changed policy.
                return [] if (policy.poll() != settings or policy.queue_order != queue_order
                              or (errors and not done)) else fetch()

            for row, result in split_batch(
                rows, a.parallel, mac_slots, primary, metal,
                refill=refill if mac_slots and dispatch_mode == "continuous" else None,
                prefer_photos=mac_routing == "photo-first",
                mac_video_slots=mac_video_limit,
            ):
                done += result["status"] == "ok"
                errors += result["status"] == "error"
                if a.dry_run:
                    print("%s\t%s\t%s\t%s" % (result["status"], row["path"], result["summary"] or result["error"], ",".join(result["tags"] or [])))
                    continue
                batch.append((row, result))
                if len(batch) == a.batch_size:
                    persist(batch, a, metrics, seen)
                    batch.clear()
            if a.dry_run:
                break
            if batch:
                persist(batch, a, metrics, seen)
            if errors > previous_errors and not done:   # no working backend
                print("whole batch failed; stopping", file=sys.stderr)
                break
    n = done + errors
    print("ok=%d errors=%d seconds=%.1f per_item=%.1f" % (done, errors, time.time() - t0, (time.time() - t0) / max(n, 1)))
    return 0


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["run"])
    ap.add_argument("--index", required=True)
    ap.add_argument("--library", required=True)
    ap.add_argument("--endpoint", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--enricher", required=True)
    ap.add_argument("--limit", type=int, default=10 ** 9)
    ap.add_argument("--batch-size", type=int, default=50)
    ap.add_argument("--parallel", type=int, default=os.environ.get("KI_SUMMARY_PARALLEL", "1"),
                    help="Maximum summaries in flight, sharing a single Parquet writer")
    ap.add_argument("--mac-assist", action="store_true", default=os.environ.get("KI_MAC_BONSAI") == "1",
                    help="Share pending Bonsai summaries with the authenticated Mac worker while it is available")
    ap.add_argument("--dispatch-mode", choices=("batch", "continuous"),
                    default=os.environ.get("KI_GPU_DISPATCH_MODE", "continuous"))
    ap.add_argument("--dispatch-size", type=int, default=os.environ.get("KI_GPU_DISPATCH_SIZE", "0"),
                    help="Items per queue read with the Mac available. Zero chooses a size from the slot count.")
    ap.add_argument("--mac-routing", choices=("fifo", "photo-first"),
                    default=os.environ.get("KI_MAC_ROUTING", "photo-first"))
    ap.add_argument("--frames", type=int, default=8)
    ap.add_argument('--video-edge', type=int, choices=(768, 1024), default=1024)
    ap.add_argument('--video-prompt', choices=('baseline', 'story'), default='baseline')
    ap.add_argument('--video-tokens', type=int, choices=(192, 256, 384), default=384)
    ap.add_argument('--mac-video-parallel', type=int, choices=(1, 2, 4), default=None,
                    help='Cap Mac video requests while allowing the discovered photo capacity')
    ap.add_argument('--video-decode-threads', type=int, choices=(0, 1, 2), default=0,
                    help='Bound FFmpeg decoder threads and serialize preview filters/encoding; zero keeps defaults')
    ap.add_argument("--min-free-mib", type=int, default=3000)
    ap.add_argument("--smi-cmd", default="nvidia-smi")
    ap.add_argument("--api", choices=["openai", "ollama"], default="openai", help="openai = /v1/chat/completions; ollama = native /api/chat (honors think:false)")
    ap.add_argument("--num-ctx", type=int, default=8192, help="context length for --api ollama (8 frames x ~300 tokens + transcript)")
    ap.add_argument("--extra-json", default="{}", help='extra request fields merged into the chat body, e.g. \'{"think": false}\' to stop reasoning models burning tokens')
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--prom", default=os.environ.get("KI_PIPELINE_PROM"),
                    help="live pipeline metrics textfile for node-exporter (or KI_PIPELINE_PROM); ignored by --dry-run")
    args = ap.parse_args(argv)
    if args.parallel < 1:
        ap.error("--parallel must be positive")
    if not 1 <= args.frames <= 8:
        ap.error('--frames must be between one and eight')
    if not 0 <= args.dispatch_size <= 512:
        ap.error("--dispatch-size must be between 0 and 512")
    args.extra = json.loads(args.extra_json)
    if args.dry_run:
        return run(args)
    # One writer owns queue selection and publication for this index. The kernel
    # releases the lock even after an abrupt exit or host reboot.
    with open(os.path.join(args.index, ".media-summary.lock"), "a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("Another summary worker already owns this index", file=sys.stderr)
            return 75
        return run(args)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
