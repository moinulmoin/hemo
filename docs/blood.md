# Blood 0.0.24 for app authors

One namespace per app. Names are case sensitive. Use `str`, `bool`, `u64`
for counts/byte offsets and `f32` for layout. Interpolate with `${value}`.
Newlines separate fields; use commas between fields on one line. A trailing
expression returns the value; both branches of an expression need compatible types.
For multiple similar controls, see the lists guide before adding fields to
State. A vector of records and one message with an ID scale better than
one field and one message per control.

Use `let` even for a local you later update. A parameter is read-only unless
marked `mut`; also pass `mut` at the call. To keep a non-copy value after
storing it, use `.clone()`; otherwise `move` it on its final use. `str.len`
counts bytes; `Vec<T>.len()` is a method. A `[u8]` parameter borrows bytes.

Match an enum with `.Variant` patterns and `=>`. `.Some(value)` and `.None`
are Option cases. Check a case with `is`; do not compare payloads to strings.
Use `()` for a no-op. A view builder block takes `mut v =>` inside its braces.

For a complete app, see `docs blood-example`.
