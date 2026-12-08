"""Ordered edits and the candidate state for one patch line.

A session owns a private copy of the adopted routing table's array containers.
Route values are immutable signed ints and route names/keys never change, so
copying every array with ``list(...)`` fully isolates the batch's mutations
(insert/pop/index assignment/move) from the adopted table.  Operations run in
input order against the state left by earlier operations of the same line.
The first semantic failure records its zero-based operation index and stops
later operations; the candidate is simply discarded by the caller, so the
adopted table (and its revision) are untouched.  A fully successful session
hands its candidate to the relay for adoption and atomic publication.
"""

from pointer import locate

MAX_ELEMENTS = 262144


class Session:
    def __init__(self, routes):
        self.routes = {key: list(array) for key, array in routes.items()}
        self.total = sum(len(array) for array in self.routes.values())
        self.failed = None
        self.count = 0

    def apply(self, pairs):
        """Apply one parsed operation object (a list of ``(key, value)``)."""
        idx = self.count
        self.count += 1
        if self.failed is not None:
            # The line is still parsed to its end by wire, but no later op runs.
            return
        try:
            if not isinstance(pairs, list) or not pairs:
                raise ValueError('operation')
            data = dict(pairs)
            # A JSON object with repeated field names yields a smaller dict
            # than the preserved pair list; reject duplicates explicitly.
            if len(data) != len(pairs):
                raise ValueError('duplicate field')
            op = data.get('op')
            path = data.get('path')
            if op == 'move':
                required = {'op', 'path', 'from'}
            elif op in ('add', 'replace', 'test'):
                required = {'op', 'path', 'value'}
            elif op == 'remove':
                required = {'op', 'path'}
            else:
                raise ValueError('unknown operation')
            if set(data) - {'trace'} != required:
                raise ValueError('operation fields')
            if not isinstance(path, str):
                raise ValueError('path')
            if 'trace' in data and not isinstance(data['trace'], str):
                raise ValueError('trace')
            if 'value' in data:
                value = data['value']
                # bool is a subclass of int but is never an accepted value.
                if type(value) is not int or not -2147483648 <= value <= 2147483647:
                    raise ValueError('value')

            if op == 'move':
                # Source is read and removed FIRST; the destination is then
                # resolved in the resulting route arrays (insertion slots).
                src_key, src_index = locate(self.routes, data['from'])
                source = self.routes[src_key]
                moved = source.pop(src_index)
                self.total -= 1
                try:
                    dst_key, dst_index = locate(self.routes, path, True)
                except Exception:
                    # Destination unusable: restore the source element so the
                    # candidate stays coherent (the batch is rejected anyway).
                    source.insert(src_index, moved)
                    self.total += 1
                    raise
                self.routes[dst_key].insert(dst_index, moved)
                self.total += 1
            else:
                key, index = locate(self.routes, path, op == 'add')
                arr = self.routes[key]
                if op == 'add':
                    arr.insert(index, data['value'])
                    self.total += 1
                elif op == 'remove':
                    arr.pop(index)
                    self.total -= 1
                elif op == 'replace':
                    arr[index] = data['value']
                else:  # test
                    if arr[index] != data['value']:
                        raise ValueError('test mismatch')

            if self.total > MAX_ELEMENTS:
                raise ValueError('capacity')
        except (ValueError, KeyError, TypeError, IndexError):
            self.failed = idx

    def finish(self, valid):
        """Backwards-compatible finalize hook; the relay reads ``failed``."""
        return self.routes
