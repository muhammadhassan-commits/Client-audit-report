#!/bin/bash
# Wellows Site Audit Kit: one-time setup on a Mac.
# Double-click in Finder. The first time, right-click it and choose Open.
cd "$(dirname "$0")" || exit 1

PY=""
for c in python3 python3.13 python3.12 python3.11 python3.10; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
    PY="$c"
    break
  fi
done

if [ -z "$PY" ]; then
  echo
  echo "Python 3.10 or newer was not found on this Mac."
  echo
  echo "1. Download Python from https://www.python.org/downloads/ and install it."
  echo "2. Open Applications > Python 3.x and double-click Install Certificates.command."
  echo "3. Double-click setup-mac.command again."
else
  "$PY" scripts/setup_kit.py "$@"
fi

echo
read -n 1 -s -r -p "Press any key to close this window."
echo
