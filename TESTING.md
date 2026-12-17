# Validation

Development validation targets Windows 11 x64 and Python 3.13. Windows 10 support has not been verified in a clean virtual machine.

Run the suite with:

```powershell
python -m pytest -q
```

## Covered behavior

- Exact duplicates with different names, partial-hash collisions and different contents of the same size.
- One-folder and two-folder comparisons, internal duplicates, secondary-file classifications and error handling.
- Transcodes, resized videos, trims, different videos, uniform frames and temporal order.
- Separate quick and full caches, bounded quick sampling and reuse of exact-copy analysis.
- Cancellation, files changed during analysis, permission errors and Unicode paths.
- Primary-folder protection, preserving a reference, preferred keeper choices, late conflicts and partial operation failures.
- Cross-device copy verification using simulated device identities.
- Bulk selection, selections outside filters, per-preview keeper choices and explicit unlock confirmation.
- Preference validation and persistence without paths, English and Spanish interfaces, light and dark palettes, expanded frames and lazy gallery loading.
- Progress hidden when the application is idle.
- One-folder filters exclude secondary-folder options, with consistent filters after language changes.
- Visual keeper selection reaches the final removal confirmation, overlapping pairs retain valid references, and invalid selections identify affected paths.
- Matching file names and pair identifiers in the result list, full-width decision buttons and a persistent comparison toggle.
- Saved result-column visibility, required columns, restoring all columns, and applying settings without losing reviewed keepers.
- Failed quick seeks recover through bounded FFmpeg sampling on the same timestamp grid. Cancellation does not trigger recovery, and incomplete recovery remains an error.
- Real MP4 files with embedded covers, unavailable container or stream durations, and cached recovered fingerprints.
- Direct read failures are distinguished from files whose comparison is incomplete, without classifying uncertain results as absent.
- Populated result tables retain at least 20 visible rows at 1920 by 1020 and 11 at 1280 by 720 with the side comparison open.
- Both preview decision buttons return keyboard focus to the table. Arrow navigation preserves checkboxes and keeper choices.
- Adjustable dividers, alternate comparison placement and active review state survive row and preference changes.
- Real header drag and double-click events resize columns without changing removal selection. Widths survive restart, language changes and hide/show operations.
- Pending width saves flush on close, invalid widths are rejected, and preference resets apply on Save without changing column visibility.
- Generated FLV with corrupted previous-tag sizes and a renamed extension is readable through metadata, quick/full analysis and previews without changing its bytes.
- Readable videos with partial comparisons have notes instead of read errors, are excluded from the issues filter, and do not claim collection-wide absence. Non-video exact results are unaffected by video-only failures.
- Both decision buttons on either preview preserve a middle table row and its scroll position under the default sort. The selection header retains bulk selection without sorting by changing decision labels.
- Secondary no-match results remain available despite failed secondary videos and removed primary images of different sizes. Same-size unreadable primary files, primary video failures, cancelled work and unfinished comparisons remain uncertain.
- Secondary-only result filters and exported notes reflect the relevant reference scope. A stable rescan separates persistent secondary read errors from valid new files.
- Similarity settings from 50% to 69% persist and are accepted by both GUI controls and scan validation. Lowering a threshold can expose a candidate below 70% without decoding again.
- Segment matching detects independently aligned runs across internal cuts and inserted scenes, including a generated re-encoded video with mild color effects. Both timeline orientations are checked.
- Segment coverage counts each timeline sample once. Shared intros, reversed sequences, uniform frames, repeated stills and isolated captures are rejected when they do not meet the criteria. Loose thresholds require cumulative sequence evidence to reduce accidental matches.
- Segment defaults and the profile-specific 10% coverage minimum persist. Full fingerprints are reused across scans and the Apply action, while sparse quick samples require a new scan before segment matching.
- Shared sections have an explicit result label. Bulk extra-copy proposals exclude segment candidates while still selecting redundant exact copies.
- Quick segment sampling is bounded to 160 captures across the timeline. Real direct-seek and fallback readers detect a generated video with two internal cuts, and exports label coverage and ranges as estimates.
- Different sampling intervals align on a common coarser grid without double counting. Unrelated content, short intros, reversed sequences, black frames and stills are rejected. Ordinary quick fingerprints are not accepted as segment evidence.
- Quick segment defaults and the 10% coverage minimum persist. Dense fingerprints can be downsampled without mutation or decoding, separate caches are reused, switching back to dense sampling requires a rescan, and cancellation never starts recovery. An expired shared reader budget never starts more FFmpeg processes.
- Cached result classification matches the original per-file computation across randomized one- and two-folder results, including file, flag, list and option changes made after the first lookup. The index is built once while nothing changes.
- Result rows arrive in the current header order, selecting all visible rows keeps every key, and the search box filters after a short pause.
- A scan that reads files concurrently returns the same digests, errors, metadata, fingerprints, groups, matches and order as a sequential scan, in quick and full profiles. Files are actually read in parallel.
- Copies with the same content are decoded once. When the first copy fails, the next one is read on its own. Canceling, or an unexpected failure in one file, stops the other workers before the scan returns, and each phase reports its start before any file is read.
- Cache writes merge top-level values without reading the entry back, replace a whole value, start over when the file stamp changes or the stored payload is not a JSON object, and keep large integers and floats intact. Writes are grouped, committed after a batch or interval, and committed when a scan is closed or canceled.
- A file record resolves its path key once and again only if its path changes. FFmpeg lookup skips the current folder, empty and relative PATH entries, reports a missing tool and remembers a found one.
- A copy to keep is hashed once for several removals in the same batch, and a keeper changed during the batch blocks the remaining actions.
- The candidate index for 90% similarity and above returns the same video pairs as a brute-force search, including identical hashes, large shared bands, thresholds from 90% to 99% and cancellation. `find_similar` returns the same matches as comparing every pair directly.
- The segment coverage screen never changes a result: for random cut, noisy, partial and unrelated pairs, every threshold gives the unscreened result filtered by coverage, in both segment profiles. Screening in blocks gives the same results as a kept matrix, and a pair sharing too little skips the run search.
- An unrelated unreadable file or hard link leaves a verified exact group available for removal, while the unreadable file itself, its unconfirmed same-size twin (removal) and a copy to keep with a read error are refused. Canceled and unfinished scans block every action, and the window enables actions with a read-error note or disables them with the blocked note.

Creating symbolic links may be skipped when the Windows account lacks the required permission. All media fixtures are generated for the tests.

## Visual checks

```powershell
python tools/verify_ui.py --language en --theme light --selected
python tools/verify_ui.py --language en --theme dark --selected
python tools/verify_ui.py --language es --theme dark --size 1920x1020 --rows 30 --selected
python tools/verify_ui.py --language es --theme light --scale 1.5 --size 1280x720
python tools/verify_controls.py --scale 1.5
```

Generated captures are local artifacts and must not be committed. They may contain local folder paths even when the media itself is synthetic.

## Portable package

`build.py` runs an integration test against the actual executable with PATH restricted to Windows System32. It verifies bundled multimedia tools, exact and visual matching, quick segment matching of an internally cut video, report export, GUI construction and sending a generated temporary file to Recycle Bin. `tools/verify_portable.py --native` also loads the native Windows graphical backend.

## Performance context

A generated H.264 MP4 lasting 28 minutes and 2 seconds at 1280 by 720 was used to compare extraction strategies. One local run used 14 quick samples in about 0.20 seconds, compared with 1,682 full samples in about 20.77 seconds. This is not a measurement of a real user video or a performance guarantee. The test has a short regular GOP and repeated synthetic content. Other codecs, GOP structures, drives and workloads can differ substantially.

Use `tools/benchmark_video.py` to repeat this synthetic extraction benchmark. Quick mode trades recall for speed. Full mode remains available for a more sensitive comparison.

For version 1.3.6, another local run on that generated 28:02 video took 1.32 seconds to extract 106 quick segment captures, compared with 22.26 seconds for 1,682 full captures. This measures extraction only, without a collection-wide pair comparison, and does not predict performance or recall on real user videos.

For the result list, a local run with synthetic results containing one read error took 28.53 seconds to fill 4,000 rows before the result index and 0.26 seconds after it. With 50,000 rows, filling the list took 4.60 seconds and selecting all visible rows 0.42 seconds. These numbers exclude scanning and depend on the machine.

For concurrent scanning, a local run on a 12-thread processor and an NVMe drive scanned 840 generated files: 24 H.264 videos of 60 to 83 seconds at 640 by 360, 8 exact video copies, four pairs of 256 MB files and 400 pairs of small files. Sequential and concurrent times were 7.45 and 2.51 seconds for exact matching only, 23.4 and 8.2 seconds with the quick profile, 16.1 and 6.2 seconds with the full profile, and 69.9 and 23.1 seconds with the quick segment profile. More than 4 SHA-256 workers or 6 video workers gave little further gain on that machine. Files were in the operating system cache, and mechanical drives were not measured.

For candidate selection and segment matching, a local run used 30 synthetic fingerprints of 10 to 40 minutes, with video-like hash changes, scene cuts and planted edited copies. Segment matching took 2.06 seconds before and 0.42 seconds after at 90% similarity and 80% coverage, 18.5 and 3.3 seconds at 85% and 50%, 19.7 and 3.9 seconds at 80% and 30%, and 20.2 and 19.4 seconds at 70% and 10%. Real video hashes are less uniform than these synthetic ones and may leave more pairs for the full comparison.
