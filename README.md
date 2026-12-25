# Book OCR Studio

**Turn scanned books into editable Word documents — locally, with no API fees.**

Book OCR Studio is a desktop OCR application designed specifically for book digitization on macOS. It supports Azerbaijani (Latin and Cyrillic), Turkish, Russian and English.

## Download

- **[Download Book OCR Studio 0.1.0 for Mac](https://github.com/thematsur/book-ocr-studio/releases/download/v0.1.0/Book-OCR-Studio-0.1.0-Mac.zip)**
- [Release notes](https://github.com/thematsur/book-ocr-studio/releases/tag/v0.1.0)
- [Full application source archive](https://github.com/thematsur/book-ocr-studio/releases/download/v0.1.0/Book-OCR-Studio-0.1.0-Source.zip)

## Features

| Capability | Description |
| --- | --- |
| Local OCR | Tesseract, without cloud uploads or API keys |
| Book layouts | Single pages and automatic or manual spread splitting |
| Review | Side-by-side scan and editable recognized text |
| Footnotes | Experimental automatic detection, manual linking and native Word footnotes |
| Resumable processing | Save each recognized leaf and resume later |
| Word export | A5/A4, selectable typeface and heading size, DOCX and TXT |
| Interface | Azerbaijani, Turkish, Russian and English |

## Installation

1. Extract the Mac release ZIP.
2. Run Install-dependencies.command to prepare Python dependencies and Tesseract language packs.
3. Open Book OCR Studio.app. On Big Sur, compatible MacPorts may be needed for Tesseract.
4. Select a scanned PDF and the document language, then recognize a test page before processing an entire book.

## Footnotes

The program detects possible small numbered notes near the bottom of a page. For an unmatched note, type its number and text in the footnotes panel, position the cursor at the reference, and click Link note. Export produces genuine Word footnotes; unmatched notes remain visible in the document and the report.

## Preview status

Version 0.1.0 is an experimental, unsigned release. English OCR and native DOCX footnotes were tested in Linux; macOS 11+ and the other OCR languages still need real-device testing. Complex page layouts, tables and damaged scans may require manual review. No personal books, dictionaries or API credentials are published.

The complete source and installation guides are available in the separate source archive attached to the release.
