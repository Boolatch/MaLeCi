# Secure Instant Messaging Application — Week 1 Foundation

Week 1 is a networking and project-structure prototype. It does **not** implement authentication or cryptography yet.

## Requirements
- Python 3.10+ recommended
- No third-party packages required

## Project structure
- `client/` — client application
- `server/` — central server
- `common/` — shared message framing and serialization
- `tests/` — future automated tests

## Run locally
From the repository root:

1. Start the server:
   ```bash
   python -m server.server
   ```
2. In a separate terminal, start a client:
   ```bash
   python -m client.client
   ```
3. Start additional clients in additional terminals to test concurrent connections.
4. Enter text in a client. The server responds with a structured `pong`.
5. Enter `quit` to close that client.

## Week 1 protocol
Messages are JSON objects preceded by a 4-byte network-order length field. TCP is a byte stream, so the length prefix lets the receiver determine where one message ends and the next begins even if data arrives in partial chunks or combined chunks.

Example message:
```json
{
  "type": "ping",
  "payload": {
    "text": "hello"
  }
}
```

## Week 1 completion checklist
- [ ] Server starts and listens.
- [ ] Client connects and receives a welcome message.
- [ ] Client sends and receives structured messages.
- [ ] Multiple clients can connect concurrently.
- [ ] Disconnecting one client does not stop the server or other clients.
- [ ] Client can quit cleanly.
- [ ] Server can be stopped with Ctrl+C.
- [ ] Team members can run the project from a fresh clone.

## Not implemented yet
Authentication, user discovery, invitations, secure control channel, peer-to-peer chat, session keys, message encryption, endpoint migration, and GUI.
