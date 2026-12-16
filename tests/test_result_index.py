"""The cached result index must always answer like a fresh linear computation.

Classification decides whether a file may be reported without matches, so a
stale or divergent cache would violate the rule that uncertain comparisons are
never reported as "no match". The reference functions below keep the original
per-call algorithm as an oracle.
"""
import random
from pathlib import Path

from PySide6.QtCore import Qt

from comparador import models
from comparador.models import FileRecord, Match, ScanOptions, ScanResult


def reference_exact_peers(result, key):
    for group in result.exact_groups:
        if key in group:
            return [result.files[k] for k in group if k != key and result.files[k].active]
    return []


def reference_visual_peers(result, key):
    return [(result.files[m.b if m.a == key else m.a], m) for m in result.similar_matches
            if key in (m.a, m.b) and result.files[m.a].active and result.files[m.b].active]


def reference_complete(result, key):
    record = result.files[key]
    if result.cancelled or record.error or not record.active:
        return False
    if result.exact_complete:
        if not result.options.similar or not record.is_video:
            return True
        if result.video_complete and not record.video_error and record.fingerprint:
            return True
    references = [r for k, r in result.files.items() if k != key and r.active and
                  (not result.options.secondary or record.root != 'secondary' or r.root == 'primary')]
    if not result.exact_complete:
        if not result.comparison_finished or result.errors:
            return False
        if any(r.error and (r.size == record.size or not r.missing) for r in references):
            return False
    if result.options.similar and record.is_video:
        if record.video_error or not record.fingerprint or not (result.video_complete or result.comparison_finished):
            return False
        if not result.video_complete and any(r.is_video and (r.error or r.video_error or not r.fingerprint) for r in references):
            return False
    return True


def reference_classification(result, key):
    f = result.files[key]
    if not f.active:
        return 'Removed'
    if f.error:
        return 'Error or pending'
    exact = reference_exact_peers(result, key)
    visual = reference_visual_peers(result, key)
    if result.options.secondary and f.root == 'secondary':
        exact = [p for p in exact if p.root == 'primary']
        visual = [(p, m) for p, m in visual if p.root == 'primary']
    if exact:
        return 'Exact copy'
    if visual:
        return 'Possible duplicate'
    if not reference_complete(result, key):
        return 'Error or pending'
    return 'No matches detected'


def random_result(rng, tmp_path):
    secondary = rng.random() < 0.5
    options = ScanOptions(tmp_path / 'primary', tmp_path / 'secondary' if secondary else None,
                          similar=rng.random() < 0.7, video_profile=rng.choice(('fast', 'segments')))
    result = ScanResult(options)
    for i in range(rng.randint(2, 9)):
        root = 'secondary' if secondary and rng.random() < 0.5 else 'primary'
        path = str(tmp_path / root / f'file{i}{rng.choice((".mp4", ".mkv", ".txt"))}')
        record = FileRecord(path, root, Path(path).name, rng.randint(1, 3), 0, 0, i)
        record.fingerprint = {'step': 1, 'hashes': [1]} if rng.random() < 0.8 else {}
        record.error = 'read error' if rng.random() < 0.15 else ''
        record.video_error = 'video error' if rng.random() < 0.15 else ''
        record.missing = rng.random() < 0.2
        record.active = rng.random() < 0.9
        result.files[f'k{i}'] = record
    keys = list(result.files)
    shuffled = rng.sample(keys, len(keys))
    result.exact_groups = [shuffled[i:i + 2] for i in range(0, rng.randint(0, len(keys) - 1), 2) if len(shuffled[i:i + 2]) == 2]
    result.similar_matches = [Match(*rng.sample(keys, 2), 'similar') for _ in range(rng.randint(0, 4))]
    if rng.random() < 0.2:
        result.errors.append('folder error')
    result.exact_complete = rng.random() < 0.5
    result.video_complete = rng.random() < 0.5
    result.comparison_finished = rng.random() < 0.8
    result.cancelled = rng.random() < 0.1
    return result


def mutate(rng, result):
    """Change one input in place, as scans, actions, recalculation and tests do."""
    keys = list(result.files)
    record = result.files[rng.choice(keys)]
    choice = rng.randrange(10)
    if choice == 0:
        record.active = not record.active
    elif choice == 1:
        record.error = '' if record.error else 'changed'
    elif choice == 2:
        record.video_error = '' if record.video_error else 'changed'
    elif choice == 3:
        record.missing = not record.missing
    elif choice == 4:
        record.fingerprint = {} if record.fingerprint else {'step': 1, 'hashes': [1]}
    elif choice == 5:
        result.similar_matches = [Match(*rng.sample(keys, 2), 'similar')]
    elif choice == 6:
        result.similar_matches.append(Match(*rng.sample(keys, 2), 'similar'))
    elif choice == 7:
        result.errors.append('another folder error')
    elif choice == 8:
        result.options.similar = not result.options.similar
    else:
        flag = rng.choice(('exact_complete', 'video_complete', 'comparison_finished', 'cancelled'))
        setattr(result, flag, not getattr(result, flag))


def assert_matches_reference(result):
    for key in result.files:
        assert result.classification(key) == reference_classification(result, key)
        assert result.comparison_complete_for(key) == reference_complete(result, key)
        assert [p.path for p in result.exact_peers(key)] == [p.path for p in reference_exact_peers(result, key)]
        assert [(p.path, id(m)) for p, m in result.visual_peers(key)] == [(p.path, id(m)) for p, m in reference_visual_peers(result, key)]


def test_cached_index_matches_fresh_computation_across_mutations(tmp_path):
    rng = random.Random(20261216)
    for _ in range(400):
        result = random_result(rng, tmp_path)
        assert_matches_reference(result)
        for _ in range(6):
            mutate(rng, result)
            assert_matches_reference(result)


def test_index_is_built_once_while_nothing_changes(tmp_path, monkeypatch):
    builds = []
    original = models._ResultIndex.__init__

    def counting(self, result):
        builds.append(result)
        original(self, result)

    monkeypatch.setattr(models._ResultIndex, '__init__', counting)
    rng = random.Random(7)
    result = random_result(rng, tmp_path)
    result.cancelled = False
    for key in result.files:
        result.display_status(key)
        result.comparison_note(key)
    assert len(builds) == 1
    next(iter(result.files.values())).active = False
    result.classification(next(iter(result.files)))
    assert len(builds) == 2


def test_removed_reference_restores_uncertainty_immediately(tmp_path):
    options = ScanOptions(tmp_path, similar=False)
    result = ScanResult(options, comparison_finished=True)
    for name, size in (('kept.txt', 5), ('unreadable.txt', 5)):
        result.files[name] = FileRecord(str(tmp_path / name), 'primary', name, size, 0, 0, 0)
    assert result.classification('kept.txt') == 'No matches detected'
    # An unreadable file of the same size may hide an exact copy.
    result.files['unreadable.txt'].error = 'locked'
    assert result.classification('kept.txt') == 'Error or pending'
    result.files['unreadable.txt'].active = False
    assert result.classification('kept.txt') == 'No matches detected'


def test_table_rows_arrive_in_header_order(qtbot, tmp_path):
    from comparador.ui import MainWindow
    result = ScanResult(ScanOptions(tmp_path), exact_complete=True, comparison_finished=True)
    for number, name in enumerate(('b.txt', 'C.txt', 'a.txt', 'd.txt')):
        record = FileRecord(str(tmp_path / name), 'primary', name, 10 + number, 0, 0, number)
        result.files[record.key] = record
    window = MainWindow()
    qtbot.addWidget(window)
    window.scan_done(result)
    names = [window.table.item(row, 1).text() for row in range(window.table.rowCount())]
    assert names == ['a.txt', 'b.txt', 'C.txt', 'd.txt']
    window.table.sortItems(4, Qt.SortOrder.DescendingOrder)
    window.populate()
    sizes = [window.table.item(row, 4).data(Qt.ItemDataRole.UserRole + 1) for row in range(window.table.rowCount())]
    assert sizes == sorted(sizes, reverse=True)
    window.select_all_visible()
    assert set(window.selected_keys()) == set(result.files)
    qtbot.waitUntil(lambda: not window.jobs, timeout=5000)
