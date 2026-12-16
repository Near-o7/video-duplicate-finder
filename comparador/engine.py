from __future__ import annotations
from .i18n import tr
from collections import defaultdict
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path
import hashlib
import os
import threading
from .cache import Cache
from .models import Cancelled, FileRecord, ScanOptions, ScanResult, VIDEO_EXTENSIONS
from .video import cancel_check, probe, fingerprint, fast_fingerprint, fast_segment_fingerprint, sparse_segment_fingerprint, find_similar

VIDEO_ERRORS = (OSError, RuntimeError, ValueError, EOFError)


def worker_count(phase):
    """Concurrent files per phase: reading is light, decoding already uses two threads per file."""
    cpus = os.cpu_count() or 2
    if phase == 'partial':
        return 8
    if phase == 'hash':
        return max(1, min(4, cpus))
    return max(1, min(6, cpus // 2))


class _Either:
    """A cancellation token that is set when any of its events is set."""

    def __init__(self, *events):
        self.events = events

    def is_set(self):
        return any(event.is_set() for event in self.events)


class _Pool:
    """Thread pool whose results are consumed in the scan thread.

    Workers only read files and fill their own record. The cache, shared
    dictionaries and progress counters stay in the scan thread. Leaving the
    block early stops the remaining work before returning.
    """

    def __init__(self, workers, cancel):
        self.cancel = cancel
        self.stop = threading.Event()
        self.token = _Either(cancel, self.stop)
        self.executor = ThreadPoolExecutor(max(1, workers), thread_name_prefix='scan')
        self.pending = {}

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.stop.set()
        self.executor.shutdown(wait=True, cancel_futures=True)
        return False

    def submit(self, tag, fn, *args):
        self.pending[self.executor.submit(fn, *args, self.token)] = tag

    def completed(self):
        while self.pending:
            cancel_check(self.cancel)
            done, _ = wait(self.pending, timeout=0.15, return_when=FIRST_COMPLETED)
            for future in done:
                yield self.pending.pop(future), future


def hash_file(path, cancel=None):
    digest = hashlib.sha256()
    with open(path, 'rb') as stream:
        while (chunk := stream.read(4 * 1024 * 1024)):
            cancel_check(cancel)
            digest.update(chunk)
    cancel_check(cancel)
    return digest.hexdigest()

def partial_hash(record, cancel):
    digest = hashlib.sha256()
    with open(record.path, 'rb') as stream:
        for offset in sorted({0, max(0, record.size // 2 - 32768), max(0, record.size - 65536)}):
            cancel_check(cancel)
            stream.seek(offset)
            digest.update(stream.read(65536))
    if not record.unchanged():
        raise OSError(tr('The file changed while it was being read.'))
    return digest.hexdigest()

def _confirm_digest(record, cached, cancel):
    record.digest = cached or hash_file(record.path, cancel)
    if not record.unchanged():
        raise OSError(tr('The file changed during the scan.'))


def _video_cache_key(options):
    return {'fast': 'fingerprint_fast_v3', 'segments_fast': 'fingerprint_segments_fast_v1'}.get(options.video_profile, 'fingerprint_full_v3')


def _read_video(record, options, payload, shared, sample_progress, cancel):
    """Fill one record's metadata and fingerprint, reusing cached or same-content results."""
    record.metadata = payload.get('metadata') or shared.get('metadata') or probe(record.path, cancel)
    if 'video_stream_index' not in record.metadata:
        record.metadata = probe(record.path, cancel)
    updates = {'metadata': record.metadata}
    if options.similar:
        cache_key = _video_cache_key(options)
        record.fingerprint = payload.get(cache_key) or shared.get(cache_key)
        if not record.fingerprint and options.video_profile == 'segments_fast':
            dense = payload.get('fingerprint_full_v3') or shared.get('fingerprint_full_v3')
            if dense:
                record.fingerprint = sparse_segment_fingerprint(dense, record.metadata)
        if not record.fingerprint:
            if options.video_profile in ('fast', 'segments_fast'):
                reader = fast_segment_fingerprint if options.video_profile == 'segments_fast' else fast_fingerprint
                record.fingerprint = reader(record.path, record.metadata, cancel, sample_progress)
            else:
                record.fingerprint = fingerprint(record.path, record.metadata, cancel)
        updates[cache_key] = record.fingerprint
    if not record.unchanged():
        raise OSError(tr('The video changed during the scan.'))
    return updates


def _analyze_videos(videos, options, cache, cancel, progress):
    """Read videos concurrently. Files with the same content wait for the first one and reuse its result."""
    phase = tr('Analyzing video content') if options.similar else tr('Reading video metadata')
    total = len(videos)
    if videos:
        progress(phase, 0, total, videos[0].path)
    finished = [0]
    content_cache = {}
    waiting = defaultdict(list)
    reading = set()

    def start(pool, i):
        record = videos[i]
        if record.digest:
            reading.add(record.digest)

        def sample_progress(current, samples):
            progress(tr('Video sample {p0}/{p1}, file {p2}/{p3}', p0=f'{current}', p1=f'{samples}', p2=f'{i + 1}', p3=f'{total}'), finished[0], total, record.path)
        shared = content_cache.get(record.digest, {}) if record.digest else {}
        pool.submit(i, _read_video, record, options, cache.get(record), shared, sample_progress)

    with _Pool(worker_count('video'), cancel) as pool:
        for i, record in enumerate(videos):
            if record.digest and record.digest in reading:
                waiting[record.digest].append(i)
            else:
                start(pool, i)
        for i, future in pool.completed():
            record = videos[i]
            finished[0] += 1
            progress(phase, finished[0], total, record.path)
            try:
                updates = future.result()
                cache.put(record, **updates)
                if record.digest:
                    content_cache[record.digest] = updates
            except VIDEO_ERRORS as exc:
                record.video_error = str(exc)
            if record.digest:
                reading.discard(record.digest)
                followers = waiting.pop(record.digest, [])
                if record.digest in content_cache:
                    for j in followers:
                        start(pool, j)
                elif followers:
                    # Without a usable result the next copy is read on its own, as before.
                    start(pool, followers[0])
                    waiting[record.digest] = followers[1:]


def _enumerate(root, role, options, result, cancel, progress, physical):
    pending = [root]
    while pending:
        cancel_check(cancel)
        directory = pending.pop()
        try:
            with os.scandir(directory) as entries:
                for entry in entries:
                    cancel_check(cancel)
                    try:
                        if entry.is_symlink() or (hasattr(os.path, 'isjunction') and os.path.isjunction(entry.path)):
                            continue
                        if entry.is_dir(follow_symlinks=False):
                            if options.recursive:
                                pending.append(Path(entry.path))
                        elif entry.is_file(follow_symlinks=False):
                            path = Path(entry.path)
                            if options.videos_only and path.suffix.lower() not in VIDEO_EXTENSIONS:
                                continue
                            s = path.stat(follow_symlinks=False)
                            record = FileRecord(str(path), role, str(path.relative_to(root)), s.st_size, s.st_mtime_ns, s.st_dev, s.st_ino)
                            identity = (s.st_dev, s.st_ino)
                            if identity in physical and s.st_ino:
                                record.error = tr('This links to the same physical file: {p0}. It is not an independent copy.', p0=f'{physical[identity]}')
                            physical[identity] = str(path)
                            result.files[record.key] = record
                            progress(tr('Exploring folders'), len(result.files), 0, str(path))
                    except OSError as exc:
                        result.errors.append(f'{entry.path}: {exc}')
        except OSError as exc:
            result.errors.append(f'{directory}: {exc}')

def scan(options: ScanOptions, cancel=None, progress=None, cache_path=None):
    options.validate()
    cancel = cancel or threading.Event()
    progress = progress or (lambda *args: None)
    result = ScanResult(options)
    cache = Cache(cache_path)
    try:
        physical = {}
        _enumerate(options.primary, 'primary', options, result, cancel, progress, physical)
        if options.secondary:
            _enumerate(options.secondary, 'secondary', options, result, cancel, progress, physical)
        cancel_check(cancel)
        sizes = defaultdict(list)
        for record in result.files.values():
            if not record.error:
                sizes[record.size].append(record)
        samples = defaultdict(list)
        candidates = [f for group in sizes.values() if len(group) > 1 for f in group]
        if candidates:
            progress(tr('Filtering different files'), 0, len(candidates), candidates[0].path)
        partial = {}
        with _Pool(worker_count('partial'), cancel) as pool:
            for i, record in enumerate(candidates):
                pool.submit(i, partial_hash, record)
            for done, (i, future) in enumerate(pool.completed(), 1):
                progress(tr('Filtering different files'), done, len(candidates), candidates[i].path)
                try:
                    partial[i] = future.result()
                except OSError as exc:
                    candidates[i].error = str(exc)
        for i, record in enumerate(candidates):
            if i in partial:
                samples[record.size, partial[i]].append(record)
        full = [f for group in samples.values() if len(group) > 1 for f in group]
        hashes = defaultdict(list)
        if full:
            progress(tr('Confirming exact copies with SHA-256'), 0, len(full), full[0].path)
        confirmed = set()
        with _Pool(worker_count('hash'), cancel) as pool:
            for i, record in enumerate(full):
                pool.submit(i, _confirm_digest, record, cache.get(record).get('digest'))
            for done, (i, future) in enumerate(pool.completed(), 1):
                record = full[i]
                progress(tr('Confirming exact copies with SHA-256'), done, len(full), record.path)
                try:
                    future.result()
                    cache.put(record, digest=record.digest)
                    confirmed.add(i)
                except OSError as exc:
                    record.error = str(exc)
        for i, record in enumerate(full):
            if i in confirmed:
                hashes[record.digest].append(record.key)
        result.exact_groups = [group for group in hashes.values() if len(group) > 1]
        result.exact_complete = not result.errors and (not any((f.error for f in result.files.values())))
        videos = [f for f in result.files.values() if f.is_video and (not f.error)]
        _analyze_videos(videos, options, cache, cancel, progress)
        if options.similar:
            result.similar_matches = find_similar(list(result.files.values()), options.similarity, options.coverage, cancel, progress, mode=options.video_profile)
        result.video_complete = not any((f.video_error for f in videos))
        for record in result.files.values():
            if not record.error and (not record.unchanged()):
                record.error = tr('The file changed or disappeared during the scan. Scan again.')
                result.exact_complete = False
            if record.error:
                try:
                    Path(record.path).stat()
                except FileNotFoundError:
                    record.missing = True
                except OSError:
                    pass
        result.exact_groups = [[k for k in g if not result.files[k].error] for g in result.exact_groups]
        result.exact_groups = [g for g in result.exact_groups if len(g) > 1]
        result.similar_matches = [m for m in result.similar_matches if not result.files[m.a].error and (not result.files[m.b].error)]
        cancel_check(cancel)
        result.comparison_finished = True
    except Cancelled:
        result.cancelled = True
        result.exact_complete = False
        result.video_complete = False
    finally:
        cache.close()
    return result
