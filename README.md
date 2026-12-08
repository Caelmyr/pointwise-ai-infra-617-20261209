# Route Patch
Local Python 3.10+ standard-library backend. No installation or network.

Run `python3 -B patch_relay.py fixtures/initial.json --output /tmp/routes.json < fixtures/normal.ndjson`.
Run `python3 -B quicktest.py` for the normal append workflow.

The initial file is an object mapping route names to integer arrays. The output
file is an independently readable adopted configuration, containing rev/routes.
Each nonblank physical input line is a JSON array of flat operation objects.
Supported operations are add/remove/replace/test/move. op and path are required;
move also has from, add/replace/test have value, and trace is optional string.
No other or duplicate fields are allowed. Values are signed int32, never bool.
Route names do not change; all pointers address one scalar or insertion slot
in an existing route array. Details of this profile are in PROJECT-DESIGN.md.
The baseline editor supports a whole-line sequential replay. Existing normal
append, replacement and removal workflows remain available.

Resource workloads (generate before measurement):
`python3 -B fixtures/load.py trace > /tmp/patch-trace.ndjson`
`python3 -B fixtures/load.py initial > /tmp/patch-large.json`
`python3 -B fixtures/load.py sparse > /tmp/patch-sparse.ndjson`
`python3 -B fixtures/load.py dense > /tmp/patch-dense.ndjson`
Trace uses fixtures/initial.json; sparse/dense use the generated large initial.
The replay command and --output publication are part of the measured CLI.
