#!/bin/bash
# Run intentionally once. No API/account is needed. MacPorts may use sudo.
set -e
cd "$(dirname "$0")"
export PATH="/opt/local/bin:/opt/homebrew/bin:/usr/local/bin:/Library/Frameworks/Python.framework/Versions/Current/bin:$PATH"
pause() { printf '\nPress Enter to close / Нажмите Enter для закрытия.\n'; read -r _ || true; }
trap pause EXIT
PY=""
for p in /Library/Frameworks/Python.framework/Versions/Current/bin/python3 /usr/local/bin/python3 /opt/homebrew/bin/python3 /opt/local/bin/python3 "$(command -v python3 || true)"; do
  if [[ -x "$p" ]] && "$p" -c 'import sys, tkinter; assert sys.version_info >= (3,10)' 2>/dev/null; then PY="$p"; break; fi
done
if [[ -z "$PY" ]]; then
  echo "Python 3.10+ with Tk is required. Install a compatible python.org macOS installer."
  echo "https://www.python.org/downloads/macos/"
  exit 1
fi
echo "Python: $PY"
VENV="$HOME/Library/Application Support/Book OCR Studio/runtime"
if [[ ! -x "$VENV/bin/python3" ]]; then "$PY" -m venv --system-site-packages "$VENV"; fi
if ! "$VENV/bin/python3" -c 'import tkinter, fitz, PIL, docx; assert tuple(map(int,PIL.__version__.split(".")[:2])) >= (9,1)'; then
  "$VENV/bin/python3" -m pip install --only-binary=:all: "PyMuPDF==1.26.6" "Pillow>=9.1" "python-docx>=1.1"
fi
if command -v tesseract >/dev/null && tesseract --list-langs 2>/dev/null | grep -qx aze && tesseract --list-langs 2>/dev/null | grep -qx aze_cyrl && tesseract --list-langs 2>/dev/null | grep -qx tur && tesseract --list-langs 2>/dev/null | grep -qx rus && tesseract --list-langs 2>/dev/null | grep -qx eng; then
  echo "Tesseract and all five language packs already installed."
elif command -v port >/dev/null; then
  echo "Install Tesseract and language packs with MacPorts (administrator password may be requested)."
  sudo "$(command -v port)" install tesseract tesseract-aze tesseract-aze-cyrl tesseract-tur tesseract-eng tesseract-rus
elif command -v brew >/dev/null; then
  echo "Install Tesseract and its language collection using existing Homebrew."
  brew install tesseract tesseract-lang
else
  echo "Tesseract needs to be installed. For macOS Big Sur, use the compatible MacPorts installer:"
  echo "https://www.macports.org/install.php"
  echo "After installing MacPorts, run this file again."
  exit 1
fi
"$VENV/bin/python3" -c 'import fitz,PIL,docx,tkinter; print("Python dependencies: OK")'
tesseract --version | head -n 1
tesseract --list-langs
echo "Setup complete. Open Book OCR Studio.app."
