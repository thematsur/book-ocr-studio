# Privacy — Book OCR Studio

Last updated: 2026-12-27. Describes version 1.0.3 and the documented local workflow.

OCR, PDF rendering and DOCX/text export are performed locally. The program creates local project caches beneath `~/Library/Application Support/Book OCR Studio/Projects`, which may contain extracted text, page images, OCR results, file paths and edits. The original PDF is not overwritten by OCR. The app uses temporary files while running OCR. Keep your original documents and backups. Close the app before deleting project caches; deletion removes cached recognition and manual edits.

The installer may connect to package repositories to obtain Python dependencies, Tesseract and language data. The optional update check downloads release metadata and archives from GitHub. These services receive ordinary connection metadata, such as the requesting IP address. The OCR engine does not send scans to a cloud OCR provider or collect analytics.

The optional diagnostics ZIP is generated locally. It can contain original scan images, recognized text, document paths or layout information; inspect it carefully and remove anything sensitive before voluntarily sharing it. Do not publish diagnostic ZIPs with personal information or copyrighted pages without appropriate rights.

## Contact
For a privacy question, open a [GitHub issue](https://github.com/thematsur/book-ocr-studio/issues) requesting a private contact, without including private documents, identifiers, passwords, access tokens or other sensitive details. The GitHub platform and external services have their own privacy statements. This statement is not an assurance of compliance for every use or jurisdiction.
