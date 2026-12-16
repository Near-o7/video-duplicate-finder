import os

import pytest

from comparador import video


@pytest.fixture
def isolated_lookup(tmp_path, monkeypatch):
    # No bundled tools, so the lookup falls through to PATH.
    monkeypatch.setattr(video.sys, '_MEIPASS', str(tmp_path / 'bundle'), raising=False)
    video.binary.cache_clear()
    yield
    video.binary.cache_clear()


@pytest.mark.skipif(os.name != 'nt', reason='Windows executable lookup')
def test_lookup_ignores_current_and_relative_folders(tmp_path, monkeypatch, isolated_lookup):
    planted = tmp_path / 'media'
    planted.mkdir()
    (planted / 'ffmpeg.exe').write_bytes(b'')
    tools = tmp_path / 'tools'
    tools.mkdir()
    (tools / 'ffmpeg.exe').write_bytes(b'')
    monkeypatch.chdir(planted)
    monkeypatch.setenv('PATH', os.pathsep.join(['', '.', 'media', '\\media', f'"{tools}"']))
    assert video.binary('ffmpeg') == str(tools / 'ffmpeg.exe')


@pytest.mark.skipif(os.name != 'nt', reason='Windows executable lookup')
def test_missing_tool_is_reported_and_found_tool_is_remembered(tmp_path, monkeypatch, isolated_lookup):
    monkeypatch.chdir(tmp_path)
    (tmp_path / 'ffprobe.exe').write_bytes(b'')
    monkeypatch.setenv('PATH', '.')
    with pytest.raises(RuntimeError):
        video.binary('ffprobe')
    tools = tmp_path / 'tools'
    tools.mkdir()
    (tools / 'ffprobe.exe').write_bytes(b'')
    monkeypatch.setenv('PATH', str(tools))
    assert video.binary('ffprobe') == str(tools / 'ffprobe.exe')
    monkeypatch.setenv('PATH', '')
    assert video.binary('ffprobe') == str(tools / 'ffprobe.exe')
