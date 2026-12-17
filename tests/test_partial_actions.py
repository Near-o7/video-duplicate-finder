import os
import threading
from pathlib import Path
from unittest.mock import patch

import pytest

import comparador.engine as engine
from comparador.engine import scan
from comparador.i18n import tr
from comparador.models import ScanOptions
from comparador.operations import actions_available, execute_actions, plan_actions


def name_keys(result):
    return {Path(f.path).name: k for k, f in result.files.items()}


def scan_with_unreadable_file(roots, tmp_path):
    """A group of two exact copies, plus an unrelated same-size file that cannot be read."""
    a, b = roots
    (a / 'keep.dat').write_bytes(b'same payload')
    (b / 'copy.dat').write_bytes(b'same payload')
    (b / 'locked.dat').write_bytes(b'other payload')
    (b / 'locked twin.dat').write_bytes(b'other payload')
    original = engine.partial_hash

    def partial(record, cancel):
        if Path(record.path).name == 'locked.dat':
            raise PermissionError('Sin permiso')
        return original(record, cancel)
    with patch.object(engine, 'partial_hash', side_effect=partial):
        return scan(ScanOptions(a, b), cache_path=tmp_path / 'c.db')


def test_unrelated_read_error_does_not_block_a_verified_group(roots, tmp_path):
    result = scan_with_unreadable_file(roots, tmp_path)
    keys = name_keys(result)
    assert not result.exact_complete and result.comparison_finished
    assert actions_available(result)
    actions = plan_actions(result, [keys['copy.dat']], 'trash')
    assert actions[0].keeper == keys['keep.dat']
    removed = []
    outcomes = execute_actions(result, actions, 'trash', trash_func=removed.append, log_path=tmp_path / 'ops.jsonl')
    assert outcomes[0]['ok'] and removed == [result.files[keys['copy.dat']].path]


def test_unreadable_file_itself_cannot_be_moved_or_removed(roots, tmp_path):
    result = scan_with_unreadable_file(roots, tmp_path)
    keys = name_keys(result)
    destination = tmp_path / 'review'
    destination.mkdir()
    for kind, target in (('trash', None), ('move', destination)):
        with pytest.raises(ValueError, match='no se pudo leer'):
            plan_actions(result, [keys['locked.dat']], kind, target)
    # Its unconfirmed twin has no verified copy to keep, so it can only be moved.
    with pytest.raises(ValueError):
        plan_actions(result, [keys['locked twin.dat']], 'trash')
    assert plan_actions(result, [keys['locked twin.dat']], 'move', destination)[0].keeper == ''


def test_copy_to_keep_with_a_read_error_is_refused(roots, tmp_path):
    result = scan_with_unreadable_file(roots, tmp_path)
    keys = name_keys(result)
    result.files[keys['keep.dat']].error = 'Unreadable'
    with pytest.raises(ValueError):
        plan_actions(result, [keys['copy.dat']], 'trash')


def test_cancelled_or_unfinished_scans_still_block_every_action(roots, tmp_path):
    a, b = roots
    (a / 'keep.dat').write_bytes(b'same')
    (b / 'copy.dat').write_bytes(b'same')
    finished = scan(ScanOptions(a, b), cache_path=tmp_path / 'c.db')
    key = name_keys(finished)['copy.dat']
    finished.cancelled = True
    assert not actions_available(finished)
    with pytest.raises(ValueError, match='incompleto'):
        plan_actions(finished, [key], 'trash')
    cancel = threading.Event()
    cancelled = scan(ScanOptions(a, b), cancel, lambda *args: cancel.set(), tmp_path / 'c.db')
    assert cancelled.cancelled and not actions_available(cancelled)
    unfinished = scan(ScanOptions(a, b), cache_path=tmp_path / 'c.db')
    unfinished.exact_complete = False
    unfinished.comparison_finished = False
    assert not actions_available(unfinished)


def test_hard_link_elsewhere_does_not_block_other_groups(roots, tmp_path):
    a, b = roots
    (a / 'keep.dat').write_bytes(b'same payload')
    (b / 'copy.dat').write_bytes(b'same payload')
    (a / 'original.bin').write_bytes(b'linked content')
    try:
        os.link(a / 'original.bin', b / 'link.bin')
    except OSError:
        pytest.skip('The volume does not support hard links')
    result = scan(ScanOptions(a, b), cache_path=tmp_path / 'c.db')
    keys = name_keys(result)
    assert not result.exact_complete
    assert plan_actions(result, [keys['copy.dat']], 'trash')[0].keeper == keys['keep.dat']
    with pytest.raises(ValueError, match='no se pudo leer'):
        plan_actions(result, [keys['link.bin']], 'trash')


def test_window_allows_actions_with_unrelated_read_errors(qtbot, roots, tmp_path):
    from PySide6.QtCore import Qt
    from comparador.ui import MainWindow
    window = MainWindow()
    qtbot.addWidget(window)
    result = scan_with_unreadable_file(roots, tmp_path)
    window.scan_done(result)
    copy = name_keys(result)['copy.dat']
    window.set_checked({copy})
    assert window.trash_button.isEnabled() and window.move_button.isEnabled()
    assert tr(' Files with read errors cannot be moved or removed.').strip() in window.selection_hint.text()
    assert not window.selection_hint.isHidden()
    result.cancelled = True
    window.update_actions()
    assert not window.trash_button.isEnabled() and not window.move_button.isEnabled()
    assert window.selection_hint.text() == tr('File actions are blocked because reading is incomplete. Review the issues and scan again.')
