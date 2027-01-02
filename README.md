# Book OCR Studio

**Turn scanned books and PDFs into editable Word documents on your Mac — locally, without cloud OCR or API fees.**

[![Latest release](https://img.shields.io/github/v/release/thematsur/book-ocr-studio?label=macOS%20release&color=a61d39)](https://github.com/thematsur/book-ocr-studio/releases/latest)
[![Downloads](https://img.shields.io/github/downloads/thematsur/book-ocr-studio/total?label=downloads&color=555)](https://github.com/thematsur/book-ocr-studio/releases)
![macOS 11+](https://img.shields.io/badge/macOS-11%2B-555)
![Offline OCR](https://img.shields.io/badge/OCR-offline-a61d39)

## Download

**[Download the latest Mac release](https://github.com/thematsur/book-ocr-studio/releases/latest)** — choose the file ending in `-Mac.zip`.

[All versions and release notes](https://github.com/thematsur/book-ocr-studio/releases) · [Report an issue](https://github.com/thematsur/book-ocr-studio/issues)

Book OCR Studio is a book-focused desktop OCR application for digitizing printed books, old scans and scanned PDFs. Designed for macOS 11+ on Intel and Apple silicon with the required local dependencies.

## What it does

| Capability | Description |
|---|---|
| **OCR** | Azerbaijani Latin/Cyrillic, Turkish, Russian, English and Arabic with installed Tesseract language models |
| **Book layout** | Single pages and spreads; scan enhancement, modest deskew, repeated margins, editable recognition areas |
| **Review** | Original scan and editable text side by side, page filters, confidence and review fragments |
| **Structure** | Paragraphs, headings, subheadings, verse, quotes, lists and estimated inline emphasis |
| **Footnotes** | Automatic candidates, manual reference linking, native Word footnotes; unmatched material in a review appendix |
| **Images & tables** | Original illustration crops, simple tables and image fallback for uncertain regions |
| **Output** | DOCX, TXT, A5 or A4, selectable fonts, heading sizes and page numbering |
| **Resume** | Locally saved recognition results, progress and estimated time, stop and resume, recent books |
| **Interface** | English, Azerbaijani, Turkish and Russian |

## Install

1. Download and extract the Mac ZIP. Quit an existing copy of the app.
2. On first installation, run **Install-dependencies.command**. If an earlier version works, reuse the installed dependencies.
3. Run **Install.command**. This builds a native launcher locally, ad-hoc signs it, and retains the previous version. Apple Command Line Tools are required. If missing, macOS can install them using `xcode-select --install`.
4. Open the installed **Book OCR Studio** from Applications.
5. For future versions, use **Help → Check for updates**. The app verifies the release ZIP's SHA-256 and prepares a local rebuild before replacing the existing copy.

The app is not Apple-notarized. The one-time installer may require normal first-launch approval; no Apple Developer membership or global security-setting changes are required. If a trusted installer is blocked by Finder, open Terminal, type `/bin/bash ` (with a trailing space), drag the extracted Install.command into Terminal, and press Enter.

**Requirements:** macOS 11+, Python 3.10+ with Tk, Tesseract 4/5 and the needed language packs, Apple Command Line Tools for local installation. MacPorts is recommended for older Intel Macs. Install-Arabic.command adds the optional Arabic pack. Arabic is automatically considered for Azerbaijani Latin/Turkish scans when the model is installed.

## A typical workflow

1. **Open PDF.** Select the OCR language, page mode and resolution in **Settings** (300–350 DPI is a useful starting point).
2. **Recognize this leaf.** Inspect one page before processing a whole book. Adjust recognition areas if needed.
3. **Recognize book.** Already recognized leaves are skipped; stop and resume at any time.
4. **Review.** Edit text and notes, check pages flagged for review. A manual note uses `1 | note text` and a corresponding `[fn:1]` in the body. Unmatched notes and uncertain material remain in a labelled recovery appendix rather than being assigned a guessed location.
5. **Export.** Choose Word or plain text. Word preferences are remembered for the next export.

The original PDF is not overwritten. Opening the same PDF with the same OCR settings resumes existing results. Changes to OCR settings open a separate cache; version 1.0.4 uses a new v9 cache for revised recognition. Existing v8 projects and edits are retained; re-recognize a book to benefit from the new engine.

## Privacy and limitations

Recognition runs locally. There is no OCR API, telemetry or per-page fee. The optional update checker contacts GitHub; diagnostics create a local ZIP containing scans and OCR results, which you may choose to share.

OCR cannot guarantee exact transcription, layout or complete recovery. Damaged scans, complex footnotes, right-to-left book binding, artistic fonts, Arabic and mixed scripts require review. Automated tests cover the English OCR engine, Word export, cache compatibility and command states in Linux. Actual macOS GUI and full multilingual recognition require testing on target hardware.

Dependencies include Tesseract, Python/Tk, Pillow, python-docx and PyMuPDF. The application is provided under [GNU AGPL v3](LICENSE); see [third-party notices](THIRD_PARTY_NOTICES.md). The application code and complete source archives are available from the corresponding releases. Mac archives include the license and notices. Earlier release archives predate this documentation.

## Azərbaycanca

Skan edilmiş kitabları redaktə edilə bilən Word sənədlərinə çevirin. OCR kompüterdə, API olmadan işləyir. **Ayarlar** bölməsində kitabın dilini seçin; əvvəlcə bir vərəqi, sonra bütün kitabı tanıyın. Word və mətn ixracı, haşiyələr və yoxlama sahələri mövcuddur.

## Türkçe

Taranmış kitapları düzenlenebilir Word belgelerine dönüştürün. Tanıma çevrimdışı yapılır; dil, sayfa yapısı ve çözünürlük **Ayarlar** bölümünden seçilir. Dipnotlar, görseller ve kontrol gerektiren parçalar korunabilir.

## Русский

Распознавание отсканированных книг на Mac без платных API. В **Настройках** выберите язык, тип страниц и разрешение. Сначала распознайте один лист, затем книгу. Экспорт в Word сохраняет доступные сноски, заголовки и нераспределённые фрагменты для проверки.

---
Book OCR · scanned PDF OCR · PDF to DOCX · book digitization · Azerbaijani OCR · Turkish OCR · Russian OCR · Arabic OCR · offline OCR · macOS · Tesseract


## Source build

Download and extract the complete [source ZIP](https://github.com/thematsur/book-ocr-studio/releases/latest), install dependencies as described above, then run `python3 app.py` from the extracted source directory. Create a Mac ZIP with `python3 build_release.py`; optional Apple signing requires a valid Developer ID and notary profile. The application source and original project documentation are AGPL v3; third-party components retain their own licenses. Version 1.0.4 separates Latin body recognition and Arabic region recognition, guards adjacent Latin words, and uses a separate cache (v9). Uncertain Arabic is preserved for review rather than silently guessed.

- [Privacy and local data](PRIVACY.md)
- [Third-party licenses and notices](THIRD_PARTY_NOTICES.md)
- [Responsible use and limitations](DISCLAIMER.md)
- [Security reporting](SECURITY.md)
- [Contributing](CONTRIBUTING.md)
- [Changelog](CHANGELOG.md)

