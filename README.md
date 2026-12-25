# Book OCR Studio

**Turn scanned books into editable Word documents — locally, with no API fees.**

Book OCR Studio is a macOS desktop OCR application for book digitization. It supports Azerbaijani (Latin and Cyrillic), Turkish, Russian and English, with optional Arabic recognition for mixed-language books.

## Download

- **[Download Book OCR Studio 0.3.0 for Mac](https://github.com/thematsur/book-ocr-studio/releases/download/v0.3.0/Book-OCR-Studio-0.3.0-Mac.zip)**
- [Release notes](https://github.com/thematsur/book-ocr-studio/releases/tag/v0.3.0)
- [Full application source archive](https://github.com/thematsur/book-ocr-studio/releases/download/v0.3.0/Book-OCR-Studio-0.3.0-Source.zip)
- [Previous releases](https://github.com/thematsur/book-ocr-studio/releases)

## Features

| Capability | Description |
| --- | --- |
| Local OCR | Tesseract, without cloud uploads or API keys |
| Book layouts | Single pages, automatic spread detection, deskew and editable recognition regions |
| Review | Side-by-side scan and editable recognized text |
| Book formatting | Paragraphs, headings, verse, quotations, alignment and manual formatting |
| Footnotes | Experimental automatic detection, manual linking and native Word footnotes |
| Recovery appendix | Unlinked notes, unplaced fragments and source scans labelled by PDF page |
| Images and tables | Illustration crops and simple ruled Word tables |
| Arabic | Optional Arabic OCR; right-to-left runs in exported Word documents |
| Resumable processing | Save each recognized leaf and resume later |
| Word export | A5/A4, selectable typeface and heading size, DOCX and TXT |
| Interface | Azerbaijani, Turkish, Russian and English |

## Installation

1. Extract the Mac release ZIP and replace the previous application.
2. If the previous version works, reuse its dependencies. For first installation, run Install-dependencies.command.
3. For Arabic, run Install-Arabic.command once and enable Include Arabic in the app.
4. Open a scanned PDF, select the book language and recognize a test page before an entire book.

## Footnotes and recovery

The program detects possible numbered or symbol-marked notes. For an unmatched note, position the cursor at the reference and click Link note. Export produces genuine Word footnotes. Unmatched notes and uncertain regions are preserved in an appendix at the end of the DOCX with source page labels. Old caches remain unchanged.

## Preview status

Version 0.3.0 is experimental and unsigned. All 17 automated tests passed in Linux, including live English OCR, native Word notes, layout, tables and recovery. Real-device macOS and Arabic/Azerbaijani OCR testing remain necessary. Scanned font styles, complex tables and damaged pages may require manual review. Exact formatting and full OCR coverage are not guaranteed. No personal books, dictionaries or API credentials are published.

The complete source and installation guides are included in the separate source archive attached to the release.
