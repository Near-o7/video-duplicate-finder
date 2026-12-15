# Video Duplicate Finder

Windows desktop app (PySide6/Qt) that finds exact duplicate files (SHA-256) and visually similar videos (FFmpeg/PyAV fingerprints), then lets the user review matches and move or recycle copies. Python 3.13, Windows 10/11 x64.

## Commands

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe main.py                       # run the app
.\.venv\Scripts\python.exe -m pytest -q                  # full suite (needs ffmpeg/ffprobe on PATH)
.\.venv\Scripts\python.exe -m pytest -q tests/test_segments.py
.\.venv\Scripts\python.exe tools/audit_public.py         # public-source audit, also run in CI
.\.venv\Scripts\python.exe tools/audit_public.py --staged  # audit staged files before committing
.\.venv\Scripts\python.exe tools/verify_ui.py --language en --theme dark   # visual capture check
.\.venv\Scripts\python.exe build.py --ffmpeg-dir PATH_TO_FFMPEG_BIN       # portable build in dist/v<version>/
.\.venv\Scripts\python.exe tools/verify_portable.py --native
```

FFmpeg and FFprobe must be on PATH or in `vendor/ffmpeg/bin`. Tests run Qt offscreen (`tests/conftest.py` sets `QT_QPA_PLATFORM=offscreen`) and generate all media fixtures themselves. CI (`.github/workflows/tests.yml`) runs the audit and pytest on `windows-latest`.

## Layout

The package is named `comparador` for historical import compatibility; do not rename it.

- `main.py`: entry point. `--self-test <dir>` runs `comparador/selftest.py`, used by `build.py` against the built executable.
- `comparador/engine.py`: scan orchestration and exact/visual matching. `video.py`: FFmpeg/PyAV reading, quick/full sampling, decoder recovery, FLV handling. `segments.py`: edited-video segment alignment.
- `comparador/cache.py`: fingerprint cache (quick, full and quick-segment caches are separate). `limits.py`: shared threshold ranges used by UI, preferences and engine validation.
- `comparador/operations.py`: move and Recycle Bin actions with safeguards. `selection.py`: bulk selection rules.
- `comparador/ui.py`, `layout.py`, `gallery.py`, `preferences_dialog.py`, `appearance.py`: Qt interface. `settings.py`: persisted preferences. `reports.py`: HTML/CSV export.
- `comparador/i18n.py` + `comparador/locales/es.json`: English strings in code are the source text; every new user-facing string needs its Spanish translation in `es.json`.
- `tools/`: audit, benchmarks, UI and portable-package verification scripts.

## Conventions

- Version lives in `comparador/__init__.py` (`__version__`). Each feature release bumps it, adds a `CHANGELOG.md` entry, and updates `README.md`, `TESTING.md` (covered behavior) and any version path such as `dist/v<version>/` in the README, and the `assemblyIdentity` version in `windows.manifest`.
- Safety rules are product requirements: the primary folder is protected by default, destructive actions always confirm, moves never overwrite, folder paths are never saved as preferences, and uncertain comparisons must never be reported as "no match".
- Video matches are candidates for manual review; automatic extra-copy selection stays limited to exact copies in segment profiles.
- Keep the repository public-safe: `tools/audit_public.py` rejects files outside its allowlist and any absolute home path or token. Never commit media, screenshots, reports, caches, `settings.json` or build output. When adding a new top-level file, add it to `ROOT_FILES` in `tools/audit_public.py`.
- Add tests in `tests/` for behavior changes, generating any media fixtures in the test.
- Feature work goes on a branch and lands through a pull request to `main`.
