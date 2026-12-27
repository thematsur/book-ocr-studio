#!/bin/bash
set -e
cd "$(dirname "$0")"
export PATH="/opt/local/bin:/opt/homebrew/bin:/usr/local/bin:/Library/Frameworks/Python.framework/Versions/Current/bin:$PATH"
trap 'printf "\nPress Enter to close / Нажмите Enter для закрытия.\n"; read -r _ || true' EXIT
APP="$PWD/Book OCR Studio.app"
VENV="$HOME/Library/Application Support/Book OCR Studio/runtime/bin/python3"
PY=""
for p in "$VENV" /Library/Frameworks/Python.framework/Versions/Current/bin/python3 /usr/local/bin/python3 /opt/homebrew/bin/python3 /opt/local/bin/python3 "$(command -v python3 || true)"; do
  if [[ -x "$p" ]] && "$p" -c 'import sys, tkinter, fitz, PIL, docx; assert sys.version_info >= (3,10)' 2>/dev/null; then PY="$p"; break; fi
done
if [[ -z "$PY" ]]; then
  echo "Run Install-dependencies.command once, then run this installer again."
  exit 1
fi
if ! /usr/bin/xcrun --find clang >/dev/null 2>&1; then
  echo "Apple Command Line Tools required. Run xcode-select --install, then retry."
  exit 1
fi
echo "Close Book OCR Studio before continuing. This installs a local ad-hoc signed build and retains the prior app."
read -r -p "Press Enter to install / Нажмите Enter для установки. " _
"$PY" "$APP/Contents/Resources/local_install.py" --install "$APP"
