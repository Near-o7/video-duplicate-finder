import sqlite3
from pathlib import Path
from unittest.mock import patch

import pytest

import comparador.cache as cache_module
from comparador.cache import Cache
from comparador.models import FileRecord


def record_for(path: Path, **changes):
    s = path.stat()
    values = dict(size=s.st_size, mtime_ns=s.st_mtime_ns, device=s.st_dev, inode=s.st_ino)
    values.update(changes)
    return FileRecord(str(path), 'primary', path.name, values['size'], values['mtime_ns'], values['device'], values['inode'])


@pytest.fixture
def record(tmp_path):
    path = tmp_path / 'video.mp4'
    path.write_bytes(b'content')
    return record_for(path)


def test_put_merges_top_level_values_without_reading_back(tmp_path, record):
    cache = Cache(tmp_path / 'c.db')
    cache.put(record, digest='abc')
    cache.put(record, metadata={'duration': 24.0, 'video_stream_index': 0})
    with patch.object(Cache, 'get', side_effect=AssertionError('put must not read the entry back')):
        cache.put(record, fingerprint_fast_v3={'step': 1.0, 'hashes': [2 ** 63 - 1, None, 7], 'reader': 'ffmpeg'})
        cache.put(record, fingerprint_fast_v3={'step': 2.0, 'hashes': [5]})
    assert cache.get(record) == {'digest': 'abc', 'metadata': {'duration': 24.0, 'video_stream_index': 0},
                                 'fingerprint_fast_v3': {'step': 2.0, 'hashes': [5]}}
    cache.close()


def test_changed_file_or_unreadable_entry_starts_a_new_payload(tmp_path, record):
    cache = Cache(tmp_path / 'c.db')
    cache.put(record, digest='old', metadata={'duration': 1.0})
    changed = record_for(Path(record.path), mtime_ns=record.mtime_ns + 1)
    assert cache.get(changed) == {}
    cache.put(changed, digest='new')
    assert cache.get(changed) == {'digest': 'new'}
    assert cache.get(record) == {}
    for broken in ('not json', '[1, 2]', '"text"'):
        cache.db.execute('UPDATE entries SET payload=?', (broken,))
        assert cache.get(changed) == {}
        cache.put(changed, digest='again')
        assert cache.get(changed) == {'digest': 'again'}
    cache.close()


def test_writes_are_grouped_and_committed_on_close(tmp_path, record, monkeypatch):
    monkeypatch.setattr(cache_module.time, 'monotonic', lambda: 0.0)
    path = tmp_path / 'c.db'
    cache = Cache(path)
    reader = sqlite3.connect(path)
    for i in range(5):
        cache.put(record, digest=f'd{i}')
    assert reader.execute('SELECT COUNT(*) FROM entries').fetchone()[0] == 0
    cache.close()
    assert reader.execute('SELECT payload FROM entries').fetchone()[0] == '{"digest":"d4"}'
    reader.close()


def test_writes_are_committed_after_a_batch_or_interval(tmp_path, monkeypatch):
    clock = [0.0]
    monkeypatch.setattr(cache_module.time, 'monotonic', lambda: clock[0])
    monkeypatch.setattr(Cache, 'COMMIT_EVERY', 3)
    path = tmp_path / 'c.db'
    cache = Cache(path)
    reader = sqlite3.connect(path)
    files = []
    for i in range(4):
        file = tmp_path / f'{i}.bin'
        file.write_bytes(bytes([i]))
        files.append(record_for(file))
    count = lambda: reader.execute('SELECT COUNT(*) FROM entries').fetchone()[0]
    for item in files[:3]:
        cache.put(item, digest='x')
    assert count() == 3
    cache.put(files[3], digest='x')
    assert count() == 3
    clock[0] = Cache.COMMIT_SECONDS
    cache.put(files[3], digest='y')
    assert count() == 4
    cache.close()
    reader.close()


def test_entries_written_before_cancelling_are_kept(roots, tmp_path):
    import threading
    from comparador.engine import scan
    from comparador.i18n import tr
    from comparador.models import ScanOptions
    a, b = roots
    (a / 'one.bin').write_bytes(b'same')
    (b / 'two.bin').write_bytes(b'same')
    cancel = threading.Event()

    def progress(phase, current, total, path):
        if phase == tr('Confirming exact copies with SHA-256') and current == total:
            cancel.set()
    cache_path = tmp_path / 'c.db'
    result = scan(ScanOptions(a, b), cancel, progress, cache_path)
    assert result.cancelled
    with sqlite3.connect(cache_path) as db:
        assert db.execute('SELECT COUNT(*) FROM entries').fetchone()[0] == 2


def test_record_key_is_resolved_once(tmp_path, record):
    with patch('comparador.models.path_key', wraps=__import__('comparador.models', fromlist=['path_key']).path_key) as resolver:
        first = record.key
        assert all(record.key == first for _ in range(100))
    assert resolver.call_count == 1
    from comparador.models import state_version
    version = state_version()
    renamed = tmp_path / 'renamed.mp4'
    record.path = str(renamed)
    assert record.key != first and record.key.endswith('renamed.mp4')
    assert state_version() == version + 1
