#!/bin/sh
set -e

# Existing named volumes may be root-owned; fix ownership then drop privileges.
if [ "$(id -u)" = "0" ]; then
    mkdir -p /app/data/uploads /app/data/backups
    chown -R appuser:appuser /app/data
    exec setpriv --reuid=10001 --regid=10001 --init-groups -- "$@"
fi

exec "$@"
