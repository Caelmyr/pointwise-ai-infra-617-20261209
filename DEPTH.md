# Backend responsibilities
wire validates streamed flat operation JSON and reports object boundaries.
pointer resolves encoded route names and array positions against live state.
patches owns the ordered edits and the candidate state for one patch.
patch_relay owns physical-line completion, revision and atomic publication of
the adopted configuration. The reader must keep language validity separate
from whether an operation can be applied to the current routing table.
