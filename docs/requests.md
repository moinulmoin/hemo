# Requests: queue a write and handle completion

Only `on` can push to `out`. Give every new operation a strictly increasing
ID starting at 1, shared across request kinds within a session. Bind the
session field in app.json. This helper for the Blood guide app takes the
next ID from the caller; call only after checking the launch read succeeded.

```blood
fn enqueue_save(s: State, id: u64, mut out: Vec<Request>) {
    let ticket = Ticket { session: s.session, id }
    out.push(.Write { ticket, text: editor_text(s.entry) })
}
```

Track the ID and the document revision you sent. On `.Host(.Result(t, outcome))`
ignore results for a different ticket or newer edits. Only `.Saved` confirms
this write. Match `.Failed(reason)` to surface the error, including Unsupported;
never report success on a missing service. Look up `Request`, `Outcome` and
`Failure` for the installed variants.

The host drains the queue after dispatch, in order. Cancel takes the original
ticket; cancellation in the same batch suppresses its write. It does not
undo a rename. Don't reuse IDs, even on retry.

For HTTPS, settings, clipboard or opening links, check the generated
`Request` declaration first. If it exposes Device, look up the action type
in `docs api` and use a fresh ticket just as for Write. Reject plain HTTP;
distinguish a non-success HTTP status from a transport failure. Do not
include secrets in URLs or recorded text. A declared operation can still
return Unsupported on a particular host.
