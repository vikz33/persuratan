#!/usr/bin/env bash
# Pemasang Persuratan untuk Ubuntu. Menjalankan ulang = memperbarui; data tidak disentuh.
set -euo pipefail
REPO=vikz33/persuratan
utama() {
  local tujuan="$HOME/persuratan" tmp
  if [ -d "$tujuan/.git" ]; then echo "$tujuan berisi sumber kode (.git), dibatalkan."; exit 1; fi
  tmp=$(mktemp -d)
  echo "Mengunduh Persuratan..."
  curl -fsSL "https://codeload.github.com/$REPO/zip/refs/heads/main" -o "$tmp/a.zip"
  python3 -I -m zipfile -e "$tmp/a.zip" "$tmp"
  local baru=""
  [ -d "$tujuan/app" ] || baru=1
  mkdir -p "$tujuan"
  cp -r "$tmp/persuratan-main/." "$tujuan/"
  rm -rf "$tmp"
  bash "$tujuan/pasang.sh" </dev/tty
  if [ -n "$baru" ]; then xdg-open "$tujuan" >/dev/null 2>&1 || true; fi
}
utama
