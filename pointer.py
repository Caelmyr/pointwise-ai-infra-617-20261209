"""Route-array pointer resolution.

A pointer has exactly two slash-separated encoded segments after the initial
slash: ``/<encoded-route-name>/<array-position>``.  Each segment is decoded
once in a single scan: ``~0`` -> ``~`` and ``~1`` -> ``/``; no other tilde
escapes exist.  The raw path is split on literal slashes *before* decoding, so
a slash produced by decoding ``~1`` is never split again.
"""


def decode_segment(segment):
    """Decode one encoded pointer segment in a single pass."""
    out = []
    i = 0
    n = len(segment)
    while i < n:
        ch = segment[i]
        if ch == '~':
            if i + 1 >= n:
                raise ValueError('pointer escape')
            nxt = segment[i + 1]
            if nxt == '0':
                out.append('~')
            elif nxt == '1':
                out.append('/')
            else:
                raise ValueError('pointer escape')
            i += 2
        else:
            out.append(ch)
            i += 1
    return ''.join(out)


def _position(segment, length, insertion):
    # '-' is the append slot, and only valid for insertion points.
    if segment == '-':
        if insertion:
            return length
        raise ValueError('index')
    # Decimal position: "0" or a nonzero digit followed by digits only.
    if not segment.isascii() or not segment.isdecimal():
        raise ValueError('index')
    if len(segment) > 1 and segment[0] == '0':
        raise ValueError('index')
    pos = int(segment)
    limit = length + (1 if insertion else 0)
    if not 0 <= pos < limit:
        raise ValueError('index')
    return pos


def locate(routes, path, insertion=False):
    """Return ``(route_key, index)`` for *path* against live *routes*.

    With ``insertion=True`` the index may equal the array length (a slot where
    an element can be inserted); ``'-'`` is accepted as that append slot.
    """
    if not isinstance(path, str) or not path.startswith('/'):
        raise ValueError('pointer')
    raw_segments = path[1:].split('/')
    if len(raw_segments) != 2:
        raise ValueError('pointer')
    key = decode_segment(raw_segments[0])
    if key not in routes:
        raise KeyError('route')
    arr = routes[key]
    index = _position(raw_segments[1], len(arr), insertion)
    return key, index
