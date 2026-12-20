#!/usr/bin/env bash
# Kaynak sürüm: masaüstü (varsayılan) veya yalnız tarayıcı sunucusu.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
python="${ORBIT_PYTHON:-.venv/bin/python}"
if [[ ! -x "$python" ]]; then
    echo "Önce README.md'deki Ubuntu kurulum adımlarını tamamlayın / Complete the Ubuntu setup in README.md." >&2
    exit 1
fi
if [[ "${1:-}" == "--browser" ]]; then
    shift
    exec "$python" main.py "$@"
fi
exec "$python" masaustu.pyw "$@"
