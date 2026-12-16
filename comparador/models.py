from __future__ import annotations
from .i18n import tr
from .limits import MIN_SIMILARITY, MAX_SIMILARITY
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
import os
import threading
import time
VIDEO_EXTENSIONS = {'.mp4', '.mkv', '.avi', '.mov', '.m4v', '.webm', '.wmv', '.mpg', '.mpeg', '.mts', '.m2ts', '.ts', '.flv', '.3gp', '.vob', '.ogv'}

class Cancelled(Exception):
    pass

def path_key(path: Path) -> str:
    return os.path.normcase(str(path.resolve()))


_state_lock = threading.Lock()
_state_version = 0


def _state_changed():
    global _state_version
    with _state_lock:
        _state_version += 1


def state_version():
    """A counter that advances whenever any tracked result object changes."""
    with _state_lock:
        return _state_version


class _Tracked:
    """Attribute assignments invalidate every cached result index.

    Classification decides whether a file may be reported as missing, so a
    stale cache would be a safety defect. Tracking every assignment, instead
    of relying on callers to invalidate, keeps cached answers identical to a
    fresh computation. Lists are covered by identity and length checks in
    ScanResult; groups inside exact_groups are treated as immutable.
    """

    def __setattr__(self, name, value):
        object.__setattr__(self, name, value)
        _state_changed()


@dataclass
class ScanOptions(_Tracked):
    primary: Path
    secondary: Path | None = None
    recursive: bool = True
    videos_only: bool = False
    similar: bool = False
    similarity: float = 90.0
    coverage: float = 80.0
    video_profile: str = 'fast'

    def validate(self):
        self.primary = self.primary.resolve()
        if not self.primary.is_dir():
            raise ValueError(tr('Choose a valid primary folder.'))
        if self.secondary:
            self.secondary = self.secondary.resolve()
            if not self.secondary.is_dir():
                raise ValueError(tr('Choose a valid secondary folder.'))
            if self.primary == self.secondary or self.primary in self.secondary.parents or self.secondary in self.primary.parents:
                raise ValueError(tr('Choose different folders. Neither folder can be inside the other.'))
        minimum_coverage = 10 if self.video_profile in ('segments', 'segments_fast') else 50
        if not MIN_SIMILARITY <= self.similarity <= MAX_SIMILARITY or not minimum_coverage <= self.coverage <= 100:
            raise ValueError(tr('Thresholds are outside the allowed range.'))
        if self.video_profile not in ('fast', 'full', 'segments', 'segments_fast'):
            raise ValueError(tr('Unknown video profile.'))

@dataclass
class FileRecord(_Tracked):
    path: str
    root: str
    relative: str
    size: int
    mtime_ns: int
    device: int
    inode: int
    digest: str = ''
    error: str = ''
    video_error: str = ''
    metadata: dict = field(default_factory=dict)
    fingerprint: dict = field(default_factory=dict)
    active: bool = True
    missing: bool = False

    @property
    def key(self):
        """Resolved once per path: the key identifies the record in its result for its whole life."""
        cached = self.__dict__.get('_key')
        if cached is None or cached[0] != self.path:
            cached = (self.path, path_key(Path(self.path)))
            # Stored without _Tracked so a lookup never invalidates cached result indexes.
            object.__setattr__(self, '_key', cached)
        return cached[1]

    @property
    def is_video(self):
        return os.path.splitext(self.path)[1].lower() in VIDEO_EXTENSIONS

    def unchanged(self) -> bool:
        try:
            p = Path(self.path)
            if p.is_symlink():
                return False
            s = p.stat()
            return (s.st_size, s.st_mtime_ns, s.st_dev, s.st_ino) == (self.size, self.mtime_ns, self.device, self.inode)
        except OSError:
            return False

@dataclass
class Match(_Tracked):
    a: str
    b: str
    kind: str
    similarity: float = 100.0
    coverage: float = 100.0
    spans: list = field(default_factory=list)
    estimated: bool = False

class _ReferencePool:
    """Aggregates over active reference files for completion checks."""

    def __init__(self):
        self.present_errors = 0
        self.missing_errors = Counter()
        self.failed_videos = 0

    @staticmethod
    def contribution(record):
        error = bool(record.error)
        return (error and not record.missing, record.size if error and record.missing else None,
                record.is_video and bool(record.error or record.video_error or not record.fingerprint))

    def add(self, record):
        present, missing_size, failed_video = self.contribution(record)
        self.present_errors += present
        if missing_size is not None:
            self.missing_errors[missing_size] += 1
        self.failed_videos += failed_video

    def uncertain_exact_reference(self, record, own):
        """Any other reference with an error that may hide an exact copy of record."""
        count = self.present_errors + self.missing_errors.get(record.size, 0)
        if own:
            present, missing_size, _ = self.contribution(record)
            count -= present + (missing_size == record.size)
        return count > 0

    def failed_video_reference(self, record, own):
        count = self.failed_videos - (own and self.contribution(record)[2])
        return count > 0


class _ResultIndex:
    """Per-key lookups built once in linear time instead of once per row."""

    def __init__(self, result):
        self.exact = {}
        for group in result.exact_groups:
            for key in group:
                self.exact.setdefault(key, group)
        self.visual = defaultdict(list)
        for match in result.similar_matches:
            self.visual[match.a].append(match)
            if match.b != match.a:
                self.visual[match.b].append(match)
        self.all_references = _ReferencePool()
        self.primary_references = _ReferencePool()
        for record in result.files.values():
            if record.active:
                self.all_references.add(record)
                if record.root == 'primary':
                    self.primary_references.add(record)
        self.classification = {}
        self.complete = {}


@dataclass
class ScanResult(_Tracked):
    options: ScanOptions
    files: dict[str, FileRecord] = field(default_factory=dict)
    exact_groups: list[list[str]] = field(default_factory=list)
    similar_matches: list[Match] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    cancelled: bool = False
    exact_complete: bool = False
    video_complete: bool = False
    comparison_finished: bool = False
    created: float = field(default_factory=time.time)

    def _index(self):
        # Capture the version before reading, so a change during the build
        # forces another build on the next call.
        signature = (state_version(), len(self.files), len(self.exact_groups), len(self.similar_matches), len(self.errors))
        cached = self.__dict__.get('_cached_index')
        if (cached and cached[0] == signature and cached[1] is self.files and cached[2] is self.exact_groups
                and cached[3] is self.similar_matches):
            return cached[4]
        index = _ResultIndex(self)
        # object.__setattr__ keeps the cache itself from advancing the version.
        object.__setattr__(self, '_cached_index', (signature, self.files, self.exact_groups, self.similar_matches, index))
        return index

    def exact_peers(self, key):
        group = self._index().exact.get(key, ())
        return [self.files[k] for k in group if k != key and self.files[k].active]

    def visual_peers(self, key):
        return [(self.files[m.b if m.a == key else m.a], m) for m in self._index().visual.get(key, ()) if self.files[m.a].active and self.files[m.b].active]

    def classification(self, key):
        index = self._index()
        status = index.classification.get(key)
        if status is None:
            status = index.classification[key] = self._classify(key)
        return status

    def _classify(self, key):
        f = self.files[key]
        if not f.active:
            return 'Removed'
        if f.error:
            return 'Error or pending'
        exact = self.exact_peers(key)
        visual = self.visual_peers(key)
        if self.options.secondary and f.root == 'secondary':
            exact = [p for p in exact if p.root == 'primary']
            visual = [(p, m) for p, m in visual if p.root == 'primary']
        if exact:
            return 'Exact copy'
        if visual:
            return 'Possible duplicate'
        if not self.comparison_complete_for(key):
            return 'Error or pending'
        return 'No matches detected'

    def comparison_complete_for(self, key):
        """A secondary file needs readable primary references, not other secondary files."""
        index = self._index()
        complete = index.complete.get(key)
        if complete is None:
            complete = index.complete[key] = self._comparison_complete(key, index)
        return complete

    def _comparison_complete(self, key, index):
        record = self.files[key]
        if self.cancelled or record.error or not record.active:
            return False
        if self.exact_complete:
            if not self.options.similar or not record.is_video:
                return True
            if self.video_complete and not record.video_error and record.fingerprint:
                return True
        # References are the other active files, or only active primary files
        # for a secondary file when two folders are compared.
        primary_only = bool(self.options.secondary) and record.root == 'secondary'
        pool = index.primary_references if primary_only else index.all_references
        own = record.active and (not primary_only or record.root == 'primary')
        if not self.exact_complete:
            if not self.comparison_finished or self.errors:
                return False
            # Extensions never establish exact equality. Even an unreadable image
            # remains an uncertain exact reference when its recorded size matches.
            if pool.uncertain_exact_reference(record, own):
                return False
        if self.options.similar and record.is_video:
            if record.video_error or not record.fingerprint or not (self.video_complete or self.comparison_finished):
                return False
            if not self.video_complete and pool.failed_video_reference(record, own):
                return False
        return True

    def display_status(self, key):
        record = self.files[key]
        if record.active and record.video_error and not record.error:
            return 'Video read error'
        status = self.classification(key)
        if status == 'Possible duplicate' and self.options.video_profile in ('segments', 'segments_fast'):
            return 'Shared video sections'
        if status == 'Error or pending' and not record.error:
            if self.exact_complete and not self.cancelled and record.fingerprint:
                return 'No matches (partial comparison)'
            return 'Comparison incomplete'
        return status

    def comparison_note(self, key):
        if self.display_status(key) == 'No matches (partial comparison)':
            return tr('This video was analyzed and compared with the readable videos. Some videos could not be read and were excluded. This does not confirm absence from the whole collection.')
        if self.display_status(key) == 'No matches detected' and (not self.exact_complete or (self.options.similar and not self.video_complete)):
            return tr('Comparison with the relevant reference files finished without matches. Issues in other files are listed separately.')
        return ''

def human_size(value):
    size = float(value)
    for unit in ('B', 'KB', 'MB', 'GB', 'TB'):
        if size < 1024 or unit == 'TB':
            return f'{size:.1f} {unit}'
        size /= 1024

def duration_text(seconds):
    if seconds is None:
        return 'N/A'
    seconds = int(seconds)
    return f'{seconds // 3600:02d}:{seconds // 60 % 60:02d}:{seconds % 60:02d}'
