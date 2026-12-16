from pathlib import Path
import shutil
import threading
import time
from unittest.mock import patch

import pytest

import comparador.engine as engine
from comparador.engine import scan
from comparador.i18n import tr
from comparador.models import ScanOptions
from comparador.video import cancel_check


def scan_threads():
    return [t for t in threading.enumerate() if t.name.startswith('scan')]


def mixed_tree(roots, media):
    primary, secondary = roots
    shutil.copy2(media['original'], primary / 'original.mp4')
    shutil.copy2(media['trimmed'], primary / 'recortado.mp4')
    shutil.copy2(media['original'], secondary / 'copia.mp4')
    shutil.copy2(media['original'], secondary / 'otra copia.mp4')
    shutil.copy2(media['converted'], secondary / 'convertido.mkv')
    shutil.copy2(media['odd_trim'], secondary / 'impar.mp4')
    shutil.copy2(media['different'], secondary / 'diferente.mp4')
    shutil.copy2(media['black'], secondary / 'negro.mp4')
    (secondary / 'dañado.mp4').write_bytes(b'not a video' * 300)
    payload = bytearray(b'x' * 300000)
    (primary / 'a.bin').write_bytes(payload)
    (secondary / 'b.bin').write_bytes(payload)
    payload[90000] = 1  # Same size and same partial hash, different content.
    (secondary / 'c.bin').write_bytes(payload)
    (secondary / 'd.bin').write_bytes(b'y' * 300000)
    return primary, secondary


def snapshot(result):
    # FFmpeg error text includes memory addresses, so only the presence of a video error is compared.
    files = [(k, f.digest, f.error, bool(f.video_error), f.metadata, f.fingerprint) for k, f in result.files.items()]
    matches = [(m.a, m.b, m.kind, m.similarity, m.coverage, m.spans, m.estimated) for m in result.similar_matches]
    return files, result.exact_groups, matches, result.exact_complete, result.video_complete


@pytest.mark.parametrize('profile', ['fast', 'full'])
def test_parallel_scan_matches_sequential_scan(roots, media, tmp_path, monkeypatch, profile):
    primary, secondary = mixed_tree(roots, media)
    options = ScanOptions(primary, secondary, similar=True, video_profile=profile)
    monkeypatch.setattr(engine, 'worker_count', lambda phase: 1)
    sequential = scan(options, cache_path=tmp_path / 'sequential.db')
    monkeypatch.setattr(engine, 'worker_count', lambda phase: 6)
    parallel = scan(options, cache_path=tmp_path / 'parallel.db')
    expected, actual = snapshot(sequential), snapshot(parallel)
    for before, after in zip(expected[0], actual[0], strict=True):
        assert after == before
    assert actual[1:] == expected[1:]
    names = {Path(f.path).name: f for f in parallel.files.values()}
    assert names['dañado.mp4'].video_error and not names['copia.mp4'].video_error
    assert sorted(len(g) for g in parallel.exact_groups) == [2, 3]
    assert parallel.similar_matches
    assert not scan_threads()


def test_files_are_read_concurrently(roots, tmp_path, monkeypatch):
    primary, secondary = roots
    for i in range(4):
        (primary / f'{i}.bin').write_bytes(bytes([i]) * 1000)
        (secondary / f'{i}.bin').write_bytes(bytes([i]) * 1000)
    lock, active, peak = threading.Lock(), [0], [0]
    original = engine.hash_file

    def slow_hash(path, cancel=None):
        with lock:
            active[0] += 1
            peak[0] = max(peak[0], active[0])
        time.sleep(0.05)
        with lock:
            active[0] -= 1
        return original(path, cancel)
    monkeypatch.setattr(engine, 'worker_count', lambda phase: 4)
    with patch.object(engine, 'hash_file', side_effect=slow_hash):
        result = scan(ScanOptions(primary, secondary), cache_path=tmp_path / 'c.db')
    assert len(result.exact_groups) == 4 and result.exact_complete
    assert peak[0] > 1


def test_same_content_videos_are_decoded_once(roots, media, tmp_path, monkeypatch):
    primary, secondary = roots
    shutil.copy2(media['original'], primary / 'original.mp4')
    for i in range(3):
        shutil.copy2(media['original'], secondary / f'copia{i}.mp4')
    shutil.copy2(media['different'], secondary / 'diferente.mp4')
    monkeypatch.setattr(engine, 'worker_count', lambda phase: 6)
    with patch.object(engine, 'fast_fingerprint', wraps=engine.fast_fingerprint) as reader:
        result = scan(ScanOptions(primary, secondary, similar=True), cache_path=tmp_path / 'c.db')
    assert reader.call_count == 2
    assert result.video_complete
    fingerprints = {Path(f.path).name: f.fingerprint for f in result.files.values()}
    assert fingerprints['copia0.mp4'] == fingerprints['copia2.mp4'] == fingerprints['original.mp4']


def test_failed_first_copy_lets_the_next_copy_read_on_its_own(roots, media, tmp_path, monkeypatch):
    primary, secondary = roots
    shutil.copy2(media['original'], primary / 'original.mp4')
    for i in range(3):
        shutil.copy2(media['original'], secondary / f'copia{i}.mp4')
    calls = []
    original = engine.fast_fingerprint

    def flaky(path, *args):
        calls.append(path)
        if len(calls) == 1:
            raise ValueError('decoder failure')
        return original(path, *args)
    monkeypatch.setattr(engine, 'worker_count', lambda phase: 6)
    with patch.object(engine, 'fast_fingerprint', side_effect=flaky):
        result = scan(ScanOptions(primary, secondary, similar=True), cache_path=tmp_path / 'c.db')
    assert len(calls) == 2
    failed = [f for f in result.files.values() if f.video_error]
    assert len(failed) == 1 and failed[0].path == calls[0]
    assert not result.video_complete
    assert all(f.fingerprint for f in result.files.values() if not f.video_error)


def test_cancel_stops_running_workers(roots, tmp_path, monkeypatch):
    primary, secondary = roots
    for i in range(6):
        (primary / f'{i}.bin').write_bytes(bytes([i]) * 1000)
        (secondary / f'{i}.bin').write_bytes(bytes([i]) * 1000)
    cancel = threading.Event()
    started = threading.Barrier(4)

    def blocking(record, token):
        if not cancel.is_set():
            started.wait(timeout=5)
            cancel.set()
        deadline = time.monotonic() + 10  # A regression fails the timing check instead of hanging.
        while time.monotonic() < deadline:
            cancel_check(token)
            time.sleep(0.01)
        return ''
    monkeypatch.setattr(engine, 'worker_count', lambda phase: 4)
    begin = time.monotonic()
    with patch.object(engine, 'partial_hash', side_effect=blocking):
        result = scan(ScanOptions(primary, secondary), cancel, cache_path=tmp_path / 'c.db')
    assert time.monotonic() - begin < 5
    assert result.cancelled and not result.exact_complete
    assert all(result.classification(k) == 'Error or pending' for k in result.files)
    assert not scan_threads()


def test_unexpected_worker_failure_stops_the_others(roots, tmp_path, monkeypatch):
    primary, secondary = roots
    for i in range(6):
        (primary / f'{i}.bin').write_bytes(bytes([i]) * 1000)
        (secondary / f'{i}.bin').write_bytes(bytes([i]) * 1000)
    first = threading.Lock()

    def failing(record, token):
        if first.acquire(blocking=False):
            time.sleep(0.05)
            raise TypeError('unexpected')
        deadline = time.monotonic() + 10  # A regression fails the timing check instead of hanging.
        while time.monotonic() < deadline:
            cancel_check(token)
            time.sleep(0.01)
        return ''
    monkeypatch.setattr(engine, 'worker_count', lambda phase: 4)
    begin = time.monotonic()
    with patch.object(engine, 'partial_hash', side_effect=failing), pytest.raises(TypeError):
        scan(ScanOptions(primary, secondary), cache_path=tmp_path / 'c.db')
    assert time.monotonic() - begin < 5
    assert not scan_threads()


def test_each_phase_reports_its_start_before_reading(roots, tmp_path, monkeypatch):
    primary, secondary = roots
    (primary / 'a.txt').write_bytes(b'same')
    (secondary / 'b.txt').write_bytes(b'same')
    events = []
    original = engine.partial_hash

    def tracked(record, token):
        events.append('read')
        return original(record, token)
    monkeypatch.setattr(engine, 'worker_count', lambda phase: 4)
    with patch.object(engine, 'partial_hash', side_effect=tracked):
        scan(ScanOptions(primary, secondary), progress=lambda phase, current, total, path: events.append((phase, current, total)),
             cache_path=tmp_path / 'c.db')
    filtering = [e for e in events if e == 'read' or e[0] == tr('Filtering different files')]
    assert filtering[0][1:] == (0, 2)
    assert [e[1] for e in filtering if e != 'read'] == [0, 1, 2]
