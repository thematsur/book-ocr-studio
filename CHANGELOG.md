# 1.0.4 — Mixed-script OCR and coverage — 2027-01-02
- Separate Azerbaijani/Turkish Latin body OCR from Arabic-localization and Arabic-only recognition; no automatic Russian fallback in a Latin project.
- Limit automatic Arabic regions to physical rows, merge fragmented glyph runs without crossing reliable Latin words, and retry uncertain Arabic rows independently.
- Restore reliable neighboring Latin text from the first pass when a masking pass loses words; preserve reading order and avoid script-direction leakage.
- Keep uncertain Arabic source images and review entries, including unlinked notes. OCR remains offline; accuracy is not guaranteed.
- Cache v9 is separate from earlier projects; v8 user edits remain intact. Re-recognize to use the improved engine.
- Regression tests include row separation, restoration, reading order and mixed-script direction. Mac GUI requires testing on hardware.

# 1.0.3 — Source and licensing update — 2026-12-27

- Provided source for versions 1.0.2 and 1.0.3 under AGPL v3; OCR engine and app behavior unchanged.
- Added third-party notices, privacy, responsible-use and security documentation. New builds copy these into the package.

# 1.0.2 — streamlined workspace
- One compact toolbar; a single export dropdown; recognition, editing, review, and view commands grouped in menus.
- Recognition and interface preferences in a separate dialog; saved Word export preferences and optional startup update checks.
- Recent books, close-book action, system language for fresh installs, empty state, more consistent disabled states and page navigation.
- Stop is available only for interruptible operations; loading/export correctly report waiting.
- Keep the existing v8 cache and OCR engine; no new recognition is required for this update.
- Mac GUI remains to be tested on hardware.

# 1.0.1
- Learn recurring visual margin templates from multiple pages, verify each match before masking; preserve original scans and manual regions.
- Auto-consider installed Arabic model on Azerbaijani Latin/Turkish scans; preserve Arabic quotations as text or original image for review.
- More conservative small separated bottom-note detection; preserve numbered questions as lists, lesson headings and underline estimates.
- v8 cache, previous caches retained. OCR stays local.
- One-time local macOS installer compiles and ad-hoc signs native launcher; updates stage local rebuilds. No Gatekeeper settings are changed. Not notarized; target Mac test required.

# 1.0.0 — first main release

- Fix diagnostic progress event format and prevent a redraw error from stranding the event queue; stop/close now continues to process completion events. A delayed explicit close option preserves already saved OCR pages.
- Retain dense graphic and reversed-text pages as original images; review their OCR separately. More cautious bottom-note classification and isolated library stamp detection.
- Improve prose paragraph continuations and avoid combining hyphenated fragments across different scripts. Keep uncertain original text.
- Preserve character-range bold/italic/underline estimates and exact matching PDF font spans. Black heading fonts; optional Word page numbers. Estimates need review on scans.
- Compact duplicate recovery regions and exact repeated OCR fragments in exported appendix; retain unknown notes and different alternatives.
- New v7 cache, old caches unchanged. No paid OCR.
- Optional macOS Developer ID signing/notarization build path (see SIGNING.md in source); unsigned release requires normal Gatekeeper approval.

# 0.6.0 — coverage and book-layout improvements

- Detect the scan gutter from content; keep single front/back covers intact and use an off-centre fold where supported by the scan.
- Preserve cover images and review their OCR text separately.
- Compare initial and final OCR results, check for omitted ink rows, and retry selected regions locally. Preserve uncertain alternatives and original crops in the review appendix.
- Re-read strongly Cyrillic regions with the installed Russian model where it improves confidence; do not transliterate genuine Russian quotations.
- Re-read small superscript/note glyphs where geometry supports it; leave ambiguous references unlinked, retain original note regions and texts.
- Preserve contents rows, leader/tab formatting, aligned numbered tables and original scans of uncertain elements.
- Retain the Arabic-only recognition and original-image fallback from 0.5.0; improve photo candidates and conservative header treatment.
- Always-visible book/run progress, active leaf, elapsed time and estimated remainder.
- Versioned v6 OCR cache keeps prior caches untouched. Re-recognize books to use the new algorithm.
- Offline. No paid API or network calls for recognition. No guarantee of perfect completeness or spelling.

# 0.5.1 — visible progress on small displays

- Reserve the two progress rows above the expandable editor; show book-wide progress, active leaf, run progress, elapsed/remaining time and review count.
- Keep cache format v5 unchanged, so 0.5.0 projects resume.

# 0.5.0 — draft: source-position recovery and recognition progress

- Map deskewed OCR geometry back to the original scan before inserting Arabic, figures and tables.
- Independent Arabic-only page pass with Latin-confidence guard; combine adjacent Arabic rows.
- Keep object placeholders even on image-only leaves.
- Session and book progress, active leaf, elapsed time and estimated remaining time.
- Distinguish informational line joins from review warnings; keep diagnostics.
- Versioned v5 cache; earlier caches remain untouched.

# 0.4.0 — diagnostics and regional recognition

- Preserve current leaf and view when applying settings; separate v4 cache.
- Arabic-only high-resolution crops, source fallback and manual Arabic zone.
- Improved automatic image regions, confirmed repeated headers, prose joins and heading geometry; conservative scan bold estimate.
- Unplaced-fragment review and manual footnote assignment.
- Local diagnostic ZIP with original scans, regions, OCR data and timing.
- Opt-in installation of SHA-256-verified official GitHub release assets, with previous app retained.

# 0.3.0 — book layout and recovery

- Poetry, headings, paragraph formatting and reading-order improvements.
- Date-aware footnote zones, symbols, end-of-document recovery appendix.
- Optional Arabic OCR and Word right-to-left runs; simple grid tables.
- Near-square spread detection, line/page-boundary hyphen repair.
- Older caches retained separately.

# 0.2.0 — regional OCR preview

- Original-coordinate editable OCR regions; marginal frame and header detection; separate higher-resolution footnotes.
- Modest deskew, image extraction and DOCX embedding; red visual identity.
- Existing 0.1.0 caches are preserved separately.

# 0.1.0 — first experimental release
- Local five-script OCR, automatic/manual spread splitting.
- Four-language UI, scan / text review, native Word footnotes.
- Resume cache, stop control, DOCX/TXT export and warning report.

