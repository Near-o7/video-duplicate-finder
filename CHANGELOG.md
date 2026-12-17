# Changelog

## Unreleased

- Built the result relationships and reference summaries once per result instead of once per row. Filling the result list with 4,000 files and one read error went from about 28 seconds to under a second in a local run.
- Any change to a file record, the result or its options invalidates the cached classification, so uncertain comparisons are still never reported as having no matches.
- Filled the result list in one pass in the current sort order, and filtered by search after a short pause instead of on every key.
- Scans read several files at once: up to 8 for the quick filter, 4 for SHA-256 and up to 6 videos, depending on the processor. Results, groups and their order are the same as a sequential scan. In a local run with 24 generated videos and 2 GB of exact copies, scans were 2.6 to 3 times faster.
- Copies with the same content still decode once: the other copies wait for the first one and reuse its fingerprint, or read on their own if it failed.
- Canceling a scan, or an unexpected error, stops the files still being read before the scan returns.
- The fingerprint cache writes in batches of up to 200 entries or every 2 seconds, and commits the rest when a scan ends or is canceled. It merges new values inside SQLite instead of reading and decoding the entry again. In a local run, 2,000 hash entries took 0.02 seconds instead of 0.99, and 2,000 video entries 0.94 seconds instead of 1.65. An entry that is not a JSON object is now ignored instead of failing.
- Each file's resolved path key is computed once instead of on every lookup, about 137 microseconds each in a local run.
- FFmpeg and FFprobe are located once per session. The PATH search now skips the current folder and relative entries, so an `ffmpeg.exe` placed in the working folder is never run instead of the installed one.
- A copy to keep is hashed once per batch of moves or removals instead of once per selected copy. It is hashed again if its size, time or identity no longer match the scan, and every action still rechecks them before acting.
- At 90% similarity and above, videos to compare are chosen with a vectorized index instead of a pure Python loop that grew with the square of all hashes. The chosen pairs are identical. In a local run with 40 synthetic videos of 10 to 40 minutes, choosing them took 0.21 seconds instead of 3.2.
- Segment comparisons first check whether enough of each timeline has any close frame to reach the coverage threshold, and skip the run search when it cannot. The check is an upper bound, so it never removes a match. In a local run with 30 synthetic videos, segment matching between 75% and 85% similarity took 3 to 4 seconds instead of about 19. At 70% and 10% coverage almost every pair still needs the full comparison.
- A file that could not be read, a hard link or a file that changed during the scan no longer blocks moving or removing every other file. Only that file is excluded, with a message that names it, and a copy to keep with a read error is refused. Canceled or unfinished scans still block all file actions, and every action still checks the selected file and the copy to keep again with SHA-256.

## 1.3.7

- Added an application icon for the main window, the taskbar and the Windows executable. The build renders a multi-size .ico from `assets/app-icon.svg`.
- Rewrote the README with a scan-profile comparison, review and safety guidance, and language details.
- Added a project guide for contributors and coding agents.

## 1.3.6

- Added an optional quick segment profile with direct seeks to at most 160 captures. It bounds pair-comparison work and estimates shared ranges while keeping the full segment profile available.
- Reused dense fingerprints when available, cached quick segment fingerprints separately, and bounded alternative-reader recovery without silently starting a full decode.
- Added English and Spanish controls, persisted defaults, estimated-coverage notes in previews and reports, and manual-only review for partial video matches.

## 1.3.5

- Added an optional edited-video segment profile that aligns ordered shared runs independently across internal cuts and inserted scenes. It reuses full-profile fingerprints and allows 10% to 100% coverage of the longer video without counting samples twice.
- Added English and Spanish profile controls, saved defaults, matched ranges in existing previews and reports, and sampling guards when applying a different profile.
- Labeled segment candidates as shared video sections. Automatic extra-copy proposals remain limited to exact copies in this profile because other video content may differ.

## 1.3.4

- Lowered minimum visual similarity from 70% to 50% in scan options, saved preferences and engine validation, using shared limits.
- Kept the 90% default and existing coverage range. Applying lower thresholds reuses existing video fingerprints.

## 1.3.3

- Scoped secondary no-match classification to primary reference files so failures in unrelated secondary videos no longer mark readable secondary comparisons as incomplete.
- Tracked completion of comparison work separately from aggregate file errors. Excluded irrelevant failed non-video references by recorded size while preserving uncertainty for possible exact matches and failed primary videos.
- Added report notes explaining completed reference comparisons when other files have issues. Kept existing file-action safeguards unchanged.

## 1.3.2

- Added signature-based FLV reading that tolerates inconsistent previous-tag sizes, including files with renamed extensions, across metadata, quick/full analysis and previews.
- Distinguished completed video comparisons against readable files from actual read failures and unfinished analysis. Added report comparison notes and kept unrelated video failures from affecting non-video exact results.
- Defaulted the table to filename sorting and prevented selection-header sorting from moving marked rows. Preview decisions now retain the active review row, scroll position and arrow navigation.

## 1.3.1

- Added column-header guidance for dragging widths and double-clicking to fit contents.
- Saved column widths automatically, retained them across restarts, language changes and column visibility changes, and flushed pending saves when closing.
- Added a Save-confirmed width reset in preferences without changing visible columns or the active review.

## 1.3.0

- Moved comparison previews to an adjustable side panel by default, with the below-table position available in preferences.
- Compacted preview cards, table rows and surrounding controls while retaining galleries, expanded images and full-path tooltips.
- Consolidated scan counts and moved explanatory text behind Scan details. Kept actionable warnings visible and hid idle progress text.
- Returned focus to the table after preview decisions so arrow navigation preserves removal selections and keeper choices.
- Preserved the active row, matching copy, collapsed panels and divider size when changing preferences.

## 1.2.2

- Added a bounded alternative FFmpeg sampler when the quick PyAV reader fails, using the same timestamps without switching to a full scan.
- Selected the actual video track consistently and excluded embedded cover images from samples and previews.
- Accepted valid stream durations when container durations are unavailable and used video duration instead of a longer audio track.
- Distinguished direct video read errors from comparisons left incomplete by other failed files, including in exported reports.
- Refreshed video metadata and fingerprint caches while retaining exact-file hashes.

## 1.2.1

- Added persisted result-column visibility controls in a dedicated settings tab, with file names and removal selection always visible.
- Restricted one-folder result filters to relevant options and hid secondary-folder controls and counts.
- Added matching file names and shared exact-group or visual-pair identifiers to the result list, alongside explicit keep and removal labels.
- Fixed conflicting keeper choices across visual pairs by retaining earlier dependents when their reference is selected for removal.
- Reused valid per-preview keeper choices in the final confirmation and added file-specific messages for unavailable references.
- Added a persistent Show comparison and Hide comparison button.
- Expanded both per-preview decision buttons to share the available horizontal space.

## 1.2.0

- Added a separate preferences window with persisted defaults, light, dark and system appearance, and English and Spanish interfaces.
- Added keeper and removal-selection controls to both comparison cards, including explicit confirmation before unlocking primary files.
- Added horizontally scrollable frame galleries with lazy loading and a larger frame viewer.
- Hid the progress bar when idle and replaced decorative punctuation in interface prose.
- Prepared an English source repository with an explicit publication allowlist and privacy checks.

## 1.1.0

- Added quick video sampling, bulk selection, clearer secondary-folder actions and a more compact interface.

## 1.0.0

- Added exact and visual duplicate matching, one-folder and two-folder modes, reports and protected file operations.
