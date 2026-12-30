#!/bin/sh
# Starts a PostgreSQL server that is a copy of `db`, and follows each of its changes.
set -e

if [ ! -s "$PGDATA/PG_VERSION" ]; then
    # Copies all files of the running server. `--write-recovery-conf` notes where they
    # came from, so that the copy will ask there for everything that happens later.
    pg_basebackup --host=db --username=shop --pgdata="$PGDATA" \
        --checkpoint=fast --write-recovery-conf --progress
fi

# `"$@"` stands for the `command` in compose.replica.yaml.
exec postgres "$@"
