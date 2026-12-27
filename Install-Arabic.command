#!/bin/bash
# Add only the optional Arabic OCR language model. No full dependency reinstall.
set -e
export PATH="/opt/local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
pause() { printf '\nPress Enter to close / Нажмите Enter для закрытия.\n'; read -r _ || true; }
trap pause EXIT
if command -v tesseract >/dev/null && tesseract --list-langs 2>/dev/null | grep -qx ara; then
  echo "Arabic OCR is already installed."
elif command -v port >/dev/null; then
  sudo "$(command -v port)" install tesseract-ara
elif command -v brew >/dev/null; then
  brew install tesseract-lang
else
  echo "Install Tesseract via Install-dependencies.command first."; exit 1
fi
tesseract --list-langs | grep -qx ara
echo "Arabic OCR: OK. Enable Include Arabic in Book OCR Studio."
