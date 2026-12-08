# Pointer and adoption contract
A pointer has exactly two slash-separated encoded segments after the initial
slash. In each segment ~0 represents tilde and ~1 represents slash; no other
tilde escapes exist. Decode each segment once, never split a decoded slash.
The second segment is a decimal array position: 0 or a digit 1..9 followed by
digits. A plus sign, negative sign or leading zero is invalid. For insertion,
index equal to length or '-' means append; other accesses require index<len.
move first reads/removes its source, then interprets its destination in the
resulting routes. Even a same-spelling source/destination follows those rules.
A failed destination invalidates the operation and cannot delete the source.

test compares one actual integer. Operations run in input order, against the
changes of earlier operations in that patch. A patch adopts all operations or
none. The first semantic failure is failed (zero-based); later operations do
not run. Outer JSON syntax failure overrides reject and reports invalid with
failed=null. Successful empty patches also increment rev. Invalid or rejected
patches preserve both adopted routes and revision. Receipts carry the adopted
routes' SHA256 of ASCII json.dumps(sort_keys=True,separators=(',',':')).
Each nonblank line gets one receipt only after LF or EOF confirms the tail.
Later patches inherit only adopted state. The --output file is replaced
atomically only on successful adoption, never with partial rejected work.

Initial state has at most4096 routes, each name <=64 decoded characters, and
at most262144 int32 elements total. The total after every successful operation
must stay within that bound. No references or aliases exist between arrays.
Operation field names <=32 characters, path/from <=256 decoded characters,
other nontrace strings <=4096 characters. trace can be arbitrarily long.
Outer object values are scalars; nested arrays/objects are outside this input
profile. JSON scalar string Unicode must be valid, including escaped pairs;
nonfinite numbers and non-JSON whitespace are invalid. CRLF is accepted.
