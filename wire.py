"""Streaming validation of one physical patch line.

A patch line is one JSON array of flat operation objects.  This reader feeds
byte chunks (any cut point is safe), validates the JSON grammar incrementally
and reports each completed operation object to ``accept(pairs)`` as a list of
``(key, value)`` pairs in source order (duplicate keys are preserved so the
session can reject them).

Memory stays bounded even when an operation carries an arbitrarily long
``trace`` string: that value is scanned and grammar-checked but never retained.
Short strings (field names, pointers) are accumulated as raw JSON token bytes
and decoded once the string closes, which transparently handles UTF-8 sequences
and ``\\u`` surrogate pairs split across chunks.
"""

import codecs
import re

# JSON insignificant whitespace.
_WS_BYTES = b' \t\r\n'
# Raw control characters are forbidden inside JSON strings.
_CONTROL_RE = re.compile(rb'[\x00-\x1f]')
_NUM_RE = re.compile(
    rb'-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?'
)
_HEX_DIGITS = frozenset(b'0123456789abcdefABCDEF')
_NUMBER_CHARS = frozenset(b'0123456789+-.eE')
_SIMPLE_ESCAPES = {
    ord('"'): '"',
    ord('\\'): '\\',
    ord('/'): '/',
    ord('b'): '\b',
    ord('f'): '\f',
    ord('n'): '\n',
    ord('r'): '\r',
    ord('t'): '\t',
}


class WireError(ValueError):
    """The line bytes are not valid JSON for a patch array."""


def decode_json_string(raw):
    """Decode the *content* of a JSON string (bytes between the quotes).

    *raw* retains escape sequences verbatim.  Ordinary runs are strict
    UTF-8; ``\\uXXXX`` units are combined into surrogate pairs.
    """
    out = []
    i = 0
    n = len(raw)
    while i < n:
        c = raw[i]
        if c == 0x5C:  # backslash
            esc = raw[i + 1]
            if esc == 0x75:  # 'u'
                unit = int(raw[i + 2:i + 6], 16)
                i += 6
                if 0xD800 <= unit <= 0xDBFF:
                    # A high surrogate must be immediately followed by a low one.
                    if (
                        i + 6 <= n
                        and raw[i] == 0x5C
                        and raw[i + 1] == 0x75
                    ):
                        low = int(raw[i + 2:i + 6], 16)
                        if 0xDC00 <= low <= 0xDFFF:
                            out.append(
                                chr(0x10000 + ((unit - 0xD800) << 10) + (low - 0xDC00))
                            )
                            i += 6
                            continue
                    out.append(chr(unit))
                else:
                    out.append(chr(unit))
                continue
            out.append(_SIMPLE_ESCAPES[esc])
            i += 2
        else:
            j = i
            while j < n and raw[j] != 0x5C:
                j += 1
            out.append(raw[i:j].decode('utf-8'))
            i = j
    return ''.join(out)


class Reader:
    """Incremental reader for a single patch line."""

    def __init__(self, accept):
        self.accept = accept
        self.buf = bytearray()
        self.i = 0
        self.state = 'start'
        # Object assembly.
        self.pairs = None
        self.key = None
        self.str_raw = None
        self.str_kind = None  # 'key' | 'value' | 'trace'
        self.num_raw = None
        self.lit_raw = None
        self.utf8_decoder = None

    # -- public API ---------------------------------------------------------

    def feed(self, data):
        if data:
            self.buf.extend(data)
        self._drive()
        # Release bytes already consumed; the unconsumed suffix (if any) stays.
        if self.i:
            del self.buf[:self.i]
            self.i = 0

    def finish(self):
        """All bytes of the physical line have been fed."""
        self._drive()
        if self.state == 'tail':
            # Only insignificant whitespace remained after the closing ']'.
            self.state = 'done'
        if self.state != 'done':
            raise WireError('incomplete patch line')

    # -- driving ------------------------------------------------------------

    def _drive(self):
        while self._step():
            pass

    @staticmethod
    def _skip_ws(buf, i):
        n = len(buf)
        while i < n and buf[i] in _WS_BYTES:
            i += 1
        return i

    def _step(self):
        b = self.buf
        n = len(b)
        i = self.i
        st = self.state

        if st == 'start':
            i = self._skip_ws(b, i)
            if i >= n:
                self.i = i
                return False
            if b[i] != 0x5B:  # '['
                raise WireError('patch line must be a JSON array')
            self.i = i + 1
            self.state = 'array_begin'
            return True

        if st == 'tail':
            i = self._skip_ws(b, i)
            if i >= n:
                self.i = i
                return False
            raise WireError('trailing content after patch array')

        if st in ('array_begin', 'array_next'):
            i = self._skip_ws(b, i)
            if i >= n:
                self.i = i
                return False
            c = b[i]
            if c == 0x7B:  # '{'
                self.i = i + 1
                self.pairs = []
                self.state = 'obj_key'
                return True
            if st == 'array_begin' and c == 0x5D:  # ']' : empty patch
                self.i = i + 1
                self.state = 'tail'
                return True
            raise WireError('patch array elements must be operation objects')

        if st == 'obj_key':
            i = self._skip_ws(b, i)
            if i >= n:
                self.i = i
                return False
            if b[i] != 0x22:  # '"'
                raise WireError('expected object field name')
            self.i = i + 1
            self.str_raw = bytearray()
            self.str_kind = 'key'
            self.state = 'str'
            return True

        if st == 'str':
            return self._scan_string()

        if st == 'obj_colon':
            i = self._skip_ws(b, i)
            if i >= n:
                self.i = i
                return False
            if b[i] != 0x3A:  # ':'
                raise WireError('expected colon after field name')
            self.i = i + 1
            self.state = 'obj_value'
            return True

        if st == 'obj_value':
            i = self._skip_ws(b, i)
            if i >= n:
                self.i = i
                return False
            c = b[i]
            if c == 0x22:  # '"'
                self.i = i + 1
                self.str_raw = bytearray()
                if self.key == 'trace':
                    # Diagnostic payload: validate but never retain its bytes.
                    self.str_kind = 'trace'
                    self.utf8_decoder = codecs.getincrementaldecoder('utf-8')(
                        errors='strict'
                    )
                else:
                    self.str_kind = 'value'
                self.state = 'str'
                return True
            if c == 0x7B or c == 0x5B:
                raise WireError('operation field values must be scalars')
            if c == 0x2D or 0x30 <= c <= 0x39:  # '-' or digit
                self.num_raw = bytearray()
                self.state = 'num'
                return True
            if c in (0x74, 0x66, 0x6E):  # t, f, n
                self.lit_raw = bytearray()
                self.state = 'lit'
                return True
            raise WireError('invalid operation field value')

        if st == 'num':
            j = self.i
            while j < n and b[j] in _NUMBER_CHARS:
                j += 1
            self.num_raw.extend(b[self.i:j])
            self.i = j
            if j >= n:
                return False  # token may continue in the next chunk
            token = bytes(self.num_raw)
            if _NUM_RE.fullmatch(token) is None:
                raise WireError('invalid number')
            if b'.' in token or b'e' in token or b'E' in token:
                value = float(token)
            else:
                value = int(token)
            self.pairs.append((self.key, value))
            self.state = 'obj_after_value'
            return True

        if st == 'lit':
            j = self.i
            while j < n and 0x61 <= b[j] <= 0x7A:  # lowercase letters
                j += 1
            self.lit_raw.extend(b[self.i:j])
            self.i = j
            if j >= n:
                return False
            token = bytes(self.lit_raw)
            if token == b'true':
                value = True
            elif token == b'false':
                value = False
            elif token == b'null':
                value = None
            else:
                raise WireError('invalid literal')
            self.pairs.append((self.key, value))
            self.state = 'obj_after_value'
            return True

        if st == 'obj_after_value':
            i = self._skip_ws(b, self.i)
            if i >= n:
                self.i = i
                return False
            c = b[i]
            if c == 0x2C:  # ','
                self.i = i + 1
                self.state = 'obj_key'
                return True
            if c == 0x7D:  # '}'
                self.i = i + 1
                pairs = self.pairs
                self.pairs = None
                self.accept(pairs)
                self.state = 'array_after_obj'
                return True
            raise WireError('expected comma or closing brace')

        if st == 'array_after_obj':
            i = self._skip_ws(b, self.i)
            if i >= n:
                self.i = i
                return False
            c = b[i]
            if c == 0x2C:  # ','
                self.i = i + 1
                self.state = 'array_next'
                return True
            if c == 0x5D:  # ']'
                self.i = i + 1
                self.state = 'tail'
                return True
            raise WireError('expected comma or closing array bracket')

        raise WireError('internal parser state')

    # -- string scanning ----------------------------------------------------

    def _feed_trace_utf8(self, run):
        try:
            self.utf8_decoder.decode(run)
        except UnicodeDecodeError as exc:
            raise WireError('invalid UTF-8 in string') from exc

    def _scan_string(self):
        """Scan string content from ``self.i`` (first byte after quote).

        Returns True once the closing quote is consumed and the parser state
        has moved on; False when more input bytes are needed.
        """
        b = self.buf
        n = len(b)
        kind = self.str_kind
        collecting = kind != 'trace'
        raw = self.str_raw if collecting else None
        i = self.i

        while True:
            if i >= n:
                self.i = n
                return False

            quote = b.find(b'"', i)
            backslash = b.find(b'\\', i)
            match = _CONTROL_RE.search(b, i)
            control = match.start() if match is not None else -1

            positions = [p for p in (quote, backslash, control) if p >= 0]
            if not positions:
                run = b[i:n]
                if collecting:
                    raw.extend(run)
                else:
                    self._feed_trace_utf8(run)
                self.i = n
                return False

            m = min(positions)
            run = b[i:m]
            if collecting:
                raw.extend(run)
            else:
                self._feed_trace_utf8(run)

            c = b[m]
            if c < 0x20:
                raise WireError('unescaped control character in string')
            if c == 0x22:  # closing quote
                self.i = m + 1
                if kind == 'trace':
                    try:
                        self.utf8_decoder.decode(b'', final=True)
                    except UnicodeDecodeError as exc:
                        raise WireError('truncated UTF-8 in string') from exc
                    self.pairs.append((self.key, ''))
                    self.state = 'obj_after_value'
                elif kind == 'key':
                    try:
                        self.key = decode_json_string(bytes(raw))
                    except UnicodeDecodeError as exc:
                        raise WireError('invalid UTF-8 in key') from exc
                    self.state = 'obj_colon'
                else:  # value
                    try:
                        text = decode_json_string(bytes(raw))
                    except UnicodeDecodeError as exc:
                        raise WireError('invalid UTF-8 in string') from exc
                    self.pairs.append((self.key, text))
                    self.state = 'obj_after_value'
                return True

            # c == 0x5C: an escape sequence.
            if m + 1 >= n:
                # Only the backslash is available; keep it for the next feed.
                self.i = m
                return False
            escaped = b[m + 1]
            if escaped in _SIMPLE_ESCAPES:
                if collecting:
                    raw.extend(b[m:m + 2])
                self.i = m + 2
                i = m + 2
                continue
            if escaped == 0x75:  # 'u'
                if m + 6 > n:
                    # Keep the whole partial \uXXXX sequence.
                    self.i = m
                    return False
                for k in range(m + 2, m + 6):
                    if b[k] not in _HEX_DIGITS:
                        raise WireError('invalid unicode escape')
                if collecting:
                    raw.extend(b[m:m + 6])
                self.i = m + 6
                i = m + 6
                continue
            raise WireError('invalid string escape')
