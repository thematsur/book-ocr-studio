# Third-party notices — Book OCR Studio

The original program source and project documentation are licensed under GNU AGPL v3 (see `LICENSE`). See the notices of separately installed dependencies; the project license does not supersede them.

| Component | License and upstream source | Packaging |
| --- | --- | --- |
| PyMuPDF 1.26.6 / MuPDF | [GNU AGPL v3 or Artifex commercial license](https://pymupdf.io/licensing); [source](https://github.com/pymupdf/PyMuPDF/tree/1.26.6) | Installed via pip; not embedded in the Mac ZIP |
| Tesseract OCR | [Apache-2.0](https://github.com/tesseract-ocr/tesseract/blob/main/LICENSE) | Installed via MacPorts/Homebrew or present on the device |
| Tesseract language data | [Apache-2.0](https://github.com/tesseract-ocr/tessdata/blob/main/LICENSE) | Installed separately; actual package versions depend on the package manager |
| Leptonica | [BSD-2-Clause](https://github.com/DanBloomberg/leptonica/blob/master/leptonica-license.txt) | Transitive OCR dependency |
| Python / Tcl/Tk | [Python PSF](https://docs.python.org/3/license.html) / [Tcl/Tk terms](https://www.tcl-lang.org/software/tcltk/license.html) | User-provided or separately installed runtime |
| Pillow | [MIT-CMU and third-party notices](https://github.com/python-pillow/Pillow/blob/main/LICENSE) | Installed via pip |
| python-docx | [MIT](https://github.com/python-openxml/python-docx/blob/master/LICENSE) | Installed via pip |
| lxml (python-docx dependency) | [BSD-style](https://github.com/lxml/lxml/blob/master/LICENSE.txt) | Installed via pip |

Check the exact wheel/package versions and transitive notices before redistributing binaries. The complete source archive supplies the application scripts, launcher, installation/build scripts and original assets. The public Mac archive has historically contained the runnable Python code but not a complete license bundle. The 1.0.3 package includes `LICENSE`, `THIRD_PARTY_NOTICES.md` and the other legal documents. See the [source repository](https://github.com/thematsur/book-ocr-studio) for source availability. Upstream components' source is available through the links above; do not remove their existing license notices. User documents, fonts, images and OCR results do not become AGPL merely because they are processed by the app.
