import itertools
import random
from unittest.mock import patch

import pytest

import comparador.segments as segments
from comparador.models import FileRecord
from comparador.segments import compare_fast_segments, compare_segments
from comparador.video import close_hash_owners, compare_pair, find_similar


def walk(rng, n):
    """Video-like hashes: small changes between frames and occasional scene cuts."""
    h, out = rng.getrandbits(63), []
    for i in range(n):
        if i % rng.randint(20, 90) == 0:
            h = rng.getrandbits(63)
        else:
            for _ in range(rng.randint(0, 3)):
                h ^= 1 << rng.randrange(63)
        out.append(h)
    return out


def noisy(rng, hashes, flips):
    out = []
    for h in hashes:
        for _ in range(rng.randint(0, flips)):
            h ^= 1 << rng.randrange(63)
        out.append(h)
    return out


def record(name, hashes, step=1.0, estimated=False):
    r = FileRecord(f'{name}.mp4', 'primary', f'{name}.mp4', 1, 0, 0, 0)
    r.metadata = {'duration': len(hashes) * step}
    r.fingerprint = {'step': step, 'hashes': hashes}
    if estimated:
        r.fingerprint.update(profile='segments_fast', estimated=True)
    return r


def brute_force_owners(hash_sets, limit):
    return sorted((j, i) for j, i in itertools.combinations(range(len(hash_sets)), 2)
                  if any((x ^ y).bit_count() <= limit for x in hash_sets[j] for y in hash_sets[i]))


def random_sets(rng, count):
    pool = [rng.getrandbits(63) for _ in range(30)]
    sets = []
    for _ in range(count):
        values = set()
        for _ in range(rng.randint(0, 40)):
            if rng.random() < 0.5:
                h = rng.choice(pool)
                for _ in range(rng.randint(0, 8)):
                    h ^= 1 << rng.randrange(63)
            else:
                h = rng.choice([0, 1, 2 ** 63 - 1, rng.getrandbits(63)])
            values.add(h)
        sets.append(values)
    return sets


def test_candidate_index_matches_brute_force():
    rng = random.Random(5)
    for _ in range(250):
        sets = random_sets(rng, rng.randint(0, 8))
        for similarity in (90, 90.5, 93, 95, 98.4, 98.5, 99):
            limit = (1 - similarity / 100) * 63
            assert close_hash_owners(sets, limit) == brute_force_owners(sets, limit)


def test_candidate_index_handles_large_shared_bands():
    rng = random.Random(6)
    # Many hashes share their low bits, which creates large groups in one band.
    sets = [{rng.getrandbits(20) << 43 for _ in range(150)} | {rng.getrandbits(63) for _ in range(50)} for _ in range(5)]
    for similarity in (90, 95, 99):
        limit = (1 - similarity / 100) * 63
        assert close_hash_owners(sets, limit) == brute_force_owners(sets, limit)


def test_candidate_index_stops_when_cancelled():
    import threading
    from comparador.models import Cancelled
    cancel = threading.Event()
    cancel.set()
    with pytest.raises(Cancelled):
        close_hash_owners([{1, 2}, {3}], 6.3, cancel)


def segment_pairs(rng, count):
    for _ in range(count):
        base = walk(rng, rng.randint(3, 300))
        kind = rng.random()
        if kind < 0.4:
            cut = rng.randint(0, len(base))
            other = noisy(rng, base[:cut] + walk(rng, rng.randint(0, 40)) + base[cut + rng.randint(0, 30):], rng.randint(0, 8))
        elif kind < 0.6:
            other = walk(rng, rng.randint(3, 300))
        else:
            other = noisy(rng, base[rng.randint(0, len(base) // 2):], rng.randint(0, 6))
        other = [None if rng.random() < 0.05 else h for h in other] or [1]
        yield base, other, rng.choice([1.0, 0.25])


def same(first, second):
    if first is None or second is None:
        return first is second
    return vars(first) == vars(second)


@pytest.mark.parametrize('estimated', [False, True])
def test_coverage_screen_never_changes_a_result(estimated):
    """With coverage 0 nothing is screened, so higher thresholds may only filter that result."""
    rng = random.Random(8)
    compare = compare_fast_segments if estimated else compare_segments
    for base, other, step in segment_pairs(rng, 120):
        a, b = record('a', base, step, estimated), record('b', other, step, estimated)
        for similarity in (90, 80, 70, 60):
            unscreened = compare(a, b, similarity, 0, None)
            for coverage in (10, 30, 50, 80):
                expected = unscreened if unscreened and unscreened.coverage + 1e-8 >= coverage else None
                assert same(compare(a, b, similarity, coverage, None), expected)


def test_blockwise_screen_matches_kept_matrix(monkeypatch):
    rng = random.Random(9)
    pairs = list(segment_pairs(rng, 80))
    expected = [compare_segments(record('a', x), record('b', y), s, c, None) for x, y, _ in pairs for s, c in ((80, 30), (70, 10))]
    monkeypatch.setattr(segments, 'MATRIX_LIMIT', 0)
    monkeypatch.setattr(segments, 'BLOCK_CELLS', 97)
    actual = [compare_segments(record('a', x), record('b', y), s, c, None) for x, y, _ in pairs for s, c in ((80, 30), (70, 10))]
    assert all(same(x, y) for x, y in zip(expected, actual, strict=True))


def test_screen_skips_the_run_search_for_insufficient_overlap():
    rng = random.Random(10)
    base = walk(rng, 600)
    # Similar durations, but only 20% of the longer video is shared: 50% coverage is out of reach.
    partial = base[100:220] + walk(rng, 400)
    with patch.object(segments, '_changing_sequence', side_effect=AssertionError('run search must not start')):
        assert compare_segments(record('a', base), record('b', partial), 80, 50, None) is None
    match = compare_segments(record('a', base), record('b', partial), 80, 10, None)
    assert match and 19 <= match.coverage <= 21


def test_find_similar_finds_the_same_pairs_at_default_and_loose_thresholds():
    rng = random.Random(11)
    records = []
    for i in range(12):
        hashes = noisy(rng, records[-1].fingerprint['hashes'][30:], 2) if i % 4 == 3 else walk(rng, rng.randint(200, 400))
        records.append(record(f'v{i}', hashes))
    ordered = sorted(records, key=lambda f: f.metadata['duration'])
    for mode, similarity, coverage in (('segments', 90, 50), ('segments', 80, 30), ('full', 90, 80)):
        matches = find_similar(records, similarity, coverage, None, mode=mode)
        # Every pair compared directly: comparisons reject short partners and pairs without close hashes themselves.
        compare = compare_segments if mode == 'segments' else compare_pair
        expected = [m for m in (compare(ordered[j], ordered[i], similarity, coverage, None)
                                for j, i in itertools.combinations(range(len(ordered)), 2)) if m]
        assert [vars(m) for m in matches] == [vars(m) for m in expected]
        if mode == 'segments':
            assert len(matches) >= 3
