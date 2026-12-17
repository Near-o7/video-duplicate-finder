<p align="center">
  <img src="assets/app-icon.svg" alt="Video Duplicate Finder icon" width="112" height="112">
</p>

<h1 align="center">Video Duplicate Finder</h1>

<p align="center">
  Find exact duplicate files and visually similar videos on Windows, review every match side by side, and clean up safely.
</p>

<p align="center">
  <a href="https://github.com/Near-o7/video-duplicate-finder/actions/workflows/tests.yml"><img src="https://github.com/Near-o7/video-duplicate-finder/actions/workflows/tests.yml/badge.svg" alt="Windows tests"></a>
  <img src="https://img.shields.io/badge/platform-Windows%2010%20%7C%2011%20x64-0f6b58" alt="Platform: Windows 10 and 11 x64">
  <img src="https://img.shields.io/badge/python-3.13-176052" alt="Python 3.13">
  <img src="https://img.shields.io/badge/languages-English%20%7C%20Spanish-4b8c76" alt="Languages: English and Spanish">
</p>

Video Duplicate Finder is a local desktop application. It scans one folder, or compares a secondary folder against a primary collection, and finds:

- **Exact copies**, confirmed with full-file SHA-256 hashes regardless of file names.
- **Similar videos**: transcodes, resized versions and trimmed copies, found by comparing visual fingerprints.
- **Shared sections in edited videos**: versions with internal cuts or inserted scenes.

Nothing is uploaded and nothing is deleted without your confirmation. Every visual match is a candidate for you to review, not an automatic decision.

## Contents

- [Features](#features)
- [Getting started](#getting-started)
- [Scan profiles](#scan-profiles)
- [Reviewing results](#reviewing-results)
- [Safety](#safety)
- [Languages and appearance](#languages-and-appearance)
- [Understanding results](#understanding-results)
- [Build a portable executable](#build-a-portable-executable)
- [Development](#development)
- [Privacy](#privacy)

## Features

- One-folder scans, or a secondary folder reviewed against a protected primary folder.
- Four video profiles, from a fast sample scan to segment matching for edited videos.
- Adjustable visual similarity (50% to 99%) and coverage thresholds. Lowering a threshold reuses existing fingerprints instead of decoding again.
- Side-by-side comparison with a horizontal frame gallery, an expanded frame view and keyboard navigation.
- A **Keep this copy** button under each preview, bulk selection of extra copies that always keeps a reference, and a **Matches with** column that names each file's matching copy.
- Move selected files without overwriting, or send them to the Recycle Bin, always after a confirmation that lists every affected file.
- HTML and UTF-8 CSV reports in the selected application language.
- English and Spanish interface, with light, dark and system themes.
- Saved preferences, including visible columns and column widths. Folder paths are never saved.
- Fingerprint caching, so later scans of the same files are much faster.
- Reads FLV files with damaged headers, including renamed ones, without modifying them.

## Getting started

### Requirements

- Windows 10 or 11, x64. Development and validation target Windows 11.
- To run from source: Python 3.13, plus FFmpeg and FFprobe, either on `PATH` or in `vendor/ffmpeg/bin`.

The portable build bundles Python, Qt, PyAV, FFmpeg and FFprobe, so it needs nothing else installed. See [Build a portable executable](#build-a-portable-executable).

### Run from source

```powershell
git clone https://github.com/Near-o7/video-duplicate-finder.git
cd video-duplicate-finder
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe main.py
```

### First scan

1. Choose one folder, or a primary and a secondary folder.
2. Choose **Exact copies only**, or include similar videos and pick a [scan profile](#scan-profiles).
3. Start the scan. Progress stays visible while work is running.
4. Click a row to compare it with its matches, then decide which copy to keep.
5. Move the selection to another folder or send it to the Recycle Bin, and review the final confirmation.

## Scan profiles

| Profile | How it reads videos | Best for | Trade-off |
| --- | --- | --- | --- |
| **Quick scan** | Seeks to at most 24 sample points | A fast first pass over a large collection | Can miss trims and edits |
| **Full scan** | Reads the whole timeline, about one frame per second | More sensitive comparison of trimmed or re-encoded copies | Slower on the first scan |
| **Edited videos by segments** | Full sampling, then aligns shared sequences in order | Versions with internal cuts or inserted scenes | Slowest; very short scenes can be missed |
| **Edited videos by segments, quick** | Seeks to at most 160 captures | A faster first pass for edited videos | Coverage and ranges are estimates; short sections can be missed |

All profiles ignore audio. Each profile keeps its own fingerprint cache, and **Apply** can switch between compatible profiles or change thresholds without decoding again. Moving to a denser profile requires a new scan, which reuses that profile's cache when it exists.

### Thresholds

- **Minimum visual similarity**: 50% to 99%, default 90%. Lower values produce more candidates to review.
- **Minimum coverage**: 50% to 100% for the quick and full profiles, 10% to 100% for the segment profiles. The default is 80%. For segment matching, coverage is the matched duration divided by the longer video's duration. For example, 3 shared minutes in a 10-minute video need a coverage of 30% or less.

## Reviewing results

- **Show files from** switches between the primary folder, the secondary folder or both when comparing two folders.
- The **Matches with** column names each file's matching copy. Exact groups share a `G` identifier and visual pairs share a `V` identifier. Hover over the cell to see every matching path.
- **Keep this copy** keeps that file and marks the other copy for removal. It does not delete anything. Keyboard focus returns to the table, so you can keep reviewing with the Up and Down arrows.
- **Select extra copies** proposes redundant copies in bulk while always keeping a reference. In the segment profiles it only proposes exact duplicates; shared video sections must be selected one by one.
- The comparison panel sits to the right of the table by default. Drag the divider to resize it, hide it with **Hide comparison**, or move it below the table in **Settings > Preferences > General > Comparison position**.
- The gallery shows three overview frames first. Scroll horizontally or choose **More frames** for more, and click a frame to enlarge it.
- Drag column borders to resize columns, or double-click a border to fit its contents. Widths are saved automatically. **Settings > Preferences > Result columns** hides optional columns, restores them or resets their widths.
- Export the results as an HTML or CSV report at any time.

## Safety

- The primary folder is protected by default. Removing a primary file requires unlocking it explicitly for the current session, and that unlock is never saved.
- Every move or Recycle Bin action shows a confirmation that lists each affected file and the copy that will be kept.
- Moves never overwrite existing files.
- If you mark a reference for removal, the files that depended on it are kept and a notice explains why. If all direct matches of a file are selected, a warning names the file and the paths that need a keeper.
- File actions require a completed scan. A file that could not be read, or that changed during the scan, cannot be moved or removed, but it no longer blocks actions on other files. Right before acting, each action checks again with SHA-256 the selected file and the copy that will be kept.

## Languages and appearance

The interface is available in **English** and **Spanish**. English is the source language, and every interface string has a Spanish translation in [`comparador/locales/es.json`](comparador/locales/es.json). Qt's own dialogs use the bundled Spanish Qt translation when Spanish is selected.

The default language setting is **System**: Spanish when Windows uses a Spanish locale, and English otherwise. Change it, along with the theme (light, dark or system), scan defaults, gallery size and visible columns, in **Settings > Preferences**. Theme and language changes keep the active comparison. Exported reports use the selected language.

## Understanding results

Similarity is a fingerprint score, not a probability that two files are interchangeable. Strong crops, watermarks, speed changes, large overlays, reframing and reordered scenes may not match.

Result states:

- **Video read error**: the video could not be read.
- **No matches (partial comparison)**: the video was analyzed and compared with the readable videos, but other videos failed to read.
- **Comparison incomplete**: work that is still unfinished.

None of these states confirms that a file is absent from the whole collection. The issues filter only lists failed or unfinished files, and exported reports keep explanations in a separate **Comparison notes** column.

<details>
<summary>More details on video reading and segment matching</summary>

- If the quick decoder fails, an alternative FFmpeg reader retries the same sample grid, with a 45-second total limit and 12 seconds per sample. It never switches to full decoding. If both readers fail, the file remains an error. Segment profiles share a 60-second recovery budget.
- Embedded cover images are excluded from video analysis and previews.
- When comparing two folders, secondary files with no match depend only on the primary reference files. Read errors in other secondary videos do not make a readable secondary file's comparison incomplete. Modified or unreadable primary files, failed primary videos, unknown directory contents and interrupted scans remain uncertain.
- FLV files are identified by their file signature, so renamed files are also recognized. Readers tolerate inconsistent previous-tag sizes without changing the original files. Successful fingerprints stay cached, and failed videos are retried on the next scan.
- Segment matching requires each accepted run to have at least three changing captures, a minimum duration and enough cumulative visual evidence. Weaker similarities need longer sequences. Uniform images, repeated stills and isolated matching captures are rejected. Results are labeled **Shared video sections**, and reports and previews include the matched time ranges.
- The quick segment profile can be derived from existing full fingerprints without decoding. A 28-minute video uses a 16-second sampling interval, so a run needs at least 48 seconds of sampled evidence. Use the full segment profile when a quick scan misses an expected match.

</details>

## Build a portable executable

```powershell
.\.venv\Scripts\python.exe build.py --ffmpeg-dir PATH_TO_FFMPEG_BIN
.\.venv\Scripts\python.exe tools/verify_portable.py --native
```

The build creates a portable folder and ZIP under `dist/v1.4.0/` with the application, its icon, the Python runtime, Qt, PyAV, FFmpeg and FFprobe. `build.py` tests the actual executable with `PATH` restricted to Windows System32 before creating the ZIP. To use the package, extract the entire ZIP and run `VideoDuplicateFinder.exe`, keeping the `_internal` folder beside it.

## Development

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe tools/audit_public.py
.\.venv\Scripts\python.exe tools/verify_ui.py --language en --theme dark
```

- The source package keeps its historical name, `comparador`, for import compatibility.
- English strings in the code are the source text. Add the Spanish translation of every new string to `comparador/locales/es.json`.
- All test media is generated during the tests. This repository contains source and synthetic tests only: packages, media samples, screenshots, reports, caches and preferences are excluded from Git.
- See [TESTING.md](TESTING.md) for validation coverage and visual checks, [CHANGELOG.md](CHANGELOG.md) for release history and [THIRD_PARTY.md](THIRD_PARTY.md) for dependency notices.

## Privacy

Everything runs locally. The application has no telemetry, account login or automatic update check, and it never uploads files, fingerprints, file names or reports. See [PRIVACY.md](PRIVACY.md) for what is stored on the device.
