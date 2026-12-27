#!/bin/bash
cd "$(dirname "$0")"
export PATH="/opt/local/bin:/opt/homebrew/bin:/usr/local/bin:/Library/Frameworks/Python.framework/Versions/Current/bin:$PATH"
VENV="$HOME/Library/Application Support/Book OCR Studio/runtime/bin/python3"
for p in "$VENV" /Library/Frameworks/Python.framework/Versions/Current/bin/python3 /usr/local/bin/python3 /opt/homebrew/bin/python3 /opt/local/bin/python3 "$(command -v python3 || true)"; do
  if [[ -x "$p" ]] && "$p" -c 'import sys, tkinter, fitz, PIL, docx; assert sys.version_info >= (3,10)' 2>/dev/null; then
    exec "$p" app.py "$@"
  fi
done
echo "Run Install-dependencies.command first."
read -r _
