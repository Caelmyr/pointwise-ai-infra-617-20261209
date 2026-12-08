"""Local patch replay with per-batch handoff and atomic configuration publish.

Physical-line protocol
----------------------
Every nonblank input line is one JSON patch array.  A line is settled only when
its terminating LF arrives (or at EOF for a final line without one):

* JSON language/shape failure            -> receipt ``invalid``, failed=null;
* first semantic/operation failure at idx -> receipt ``reject``, failed=idx;
* every operation applies                -> receipt ``commit`` and rev += 1.

Rejected and invalid lines keep the last adopted routes and revision.  Each
receipt fingerprints the routes that are actually adopted at that point, and
the --output file is atomically replaced only after a successful commit.

Bytes are read with raw ``os.read`` so a line terminated by LF while the pipe
stays open is settled immediately (no filling a read buffer to its size).
The streaming wire reader makes arbitrary chunk cuts and the 64 MiB diagnostic
strings bounded-memory safe.
"""

import argparse
import hashlib
import json
import os
import tempfile

from wire import Reader, WireError
from patches import Session


def digest(routes):
    """SHA256 of the canonical ASCII serialization of adopted routes."""
    blob = json.dumps(
        routes, sort_keys=True, separators=(',', ':'), ensure_ascii=True
    ).encode('ascii')
    return hashlib.sha256(blob).hexdigest()


def publish(path, rev, routes):
    """Atomically replace *path* with the complete adopted configuration."""
    folder = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(prefix='.route-', dir=folder)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as handle:
            json.dump(
                {'rev': rev, 'routes': routes},
                handle,
                ensure_ascii=True,
                separators=(',', ':'),
            )
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            try:
                os.unlink(tmp)
            except OSError:
                pass


def load_initial(path):
    with open(path, 'r', encoding='utf-8') as handle:
        routes = json.load(handle)
    if not isinstance(routes, dict) or len(routes) > 4096:
        raise ValueError('initial routes must be an object with at most 4096 keys')
    total = 0
    for name, array in routes.items():
        if not isinstance(name, str) or len(name) > 64:
            raise ValueError('invalid route name')
        if not isinstance(array, list):
            raise ValueError('route must be an integer array')
        for value in array:
            if type(value) is not int or not -2147483648 <= value <= 2147483647:
                raise ValueError('route values must be signed int32')
        total += len(array)
    if total > 262144:
        raise ValueError('initial state exceeds the element bound')
    return routes


class LineState:
    """Streaming parse + candidate transaction for one physical line."""

    def __init__(self, adopted_routes):
        self.session = Session(adopted_routes)
        self.reader = Reader(self.session.apply)
        self.dead = False
        self.has_content = False

    def feed(self, fragment):
        # C-level blank test across fragments of the same physical line.
        if fragment.strip(b' \t\r\n'):
            self.has_content = True
        if self.dead or not fragment:
            return
        try:
            self.reader.feed(fragment)
        except WireError:
            # The line is doomed to invalid; remaining fragments (up to LF)
            # are discarded by the pump.  The rest of the stream still parses.
            self.dead = True

    def settle(self):
        """Return ``(status, failed, candidate_routes)`` or None for a blank line."""
        if not self.has_content:
            return None
        if not self.dead:
            try:
                self.reader.finish()
            except WireError:
                self.dead = True
        if self.dead:
            return ('invalid', None, None)
        if self.session.failed is not None:
            return ('reject', self.session.failed, None)
        return ('commit', None, self.session.routes)


def main():
    parser = argparse.ArgumentParser(description='Replay JSON route patches.')
    parser.add_argument('initial')
    parser.add_argument('--output', required=True)
    parser.add_argument('--chunk-size', type=int, default=4096)
    args = parser.parse_args()
    if not 1 <= args.chunk_size <= 1048576:
        parser.error('chunk size must be within 1..1048576')

    routes = load_initial(args.initial)
    rev = 0
    batch = 0
    # The baseline table is itself an adopted, fully published version.
    publish(args.output, rev, routes)

    state = LineState(routes)

    def emit(status, failed, candidate):
        nonlocal routes, rev, batch
        if status == 'commit':
            # Hand the candidate to the next batch as the only adopted state.
            routes = candidate
            rev += 1
            publish(args.output, rev, routes)
        receipt = {
            'batch': batch,
            'status': status,
            'rev': rev,
            'failed': failed,
            'sha256': digest(routes),
        }
        print(json.dumps(receipt), flush=True)
        batch += 1

    while True:
        try:
            chunk = os.read(0, args.chunk_size)
        except OSError as exc:
            raise SystemExit('cannot read patch stream: %s' % exc)
        if not chunk:
            break
        parts = chunk.split(b'\n')
        for position, part in enumerate(parts):
            is_last_part = position == len(parts) - 1
            state.feed(part)
            if not is_last_part:
                # The LF delimiter (removed by split) confirms this line's tail.
                result = state.settle()
                if result is not None:
                    emit(*result)
                state = LineState(routes)

    # EOF settles a final line that had no trailing LF.
    result = state.settle()
    if result is not None:
        emit(*result)


if __name__ == '__main__':
    main()
