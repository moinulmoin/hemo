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
`Request` declaration first. Device takes a fresh Ticket then a DeviceAction.
Get takes a URL; Post takes the URL and a UTF-8 body. Use HTTPS only (also
for OpenLink), at most 2,048 URL bytes, no credentials or spaces. Check the
status code in Response before using its text: HTTP 404 is not a Network
failure. Never include secrets in URLs or recorded text. ReadClipboard
returns Text; WriteClipboard takes text. Even declared operations may
return Unsupported or Denied on a particular host.

This helper only queues the operation; call it from `on`, not `draw`.
In a host test use the runtime's Memory service with a queued Response
instead of contacting a real endpoint. See tests/main.blood for the fixture.

```blood
fn enqueue_get(s: State, id: u64, url: str, mut out: Vec<Request>) {
    let ticket = Ticket { session: s.session, id }
    out.push(.Device(ticket, .Get(url.clone())))
}
```
