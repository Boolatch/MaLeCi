# Secure IM — Week 3

Course prototype: RSA client authentication and protected Client–Server control channel. Builds on Week 2 length-prefixed JSON, threaded server and independent client receiver. No passwords, TLS, CA or conventional symmetric cipher are used, per the proposal.

## Setup (from project root)

Python 3.10+ recommended. In Windows PowerShell or another terminal:

```sh
python -m pip install -r requirements.txt
python generate_keys.py alice bob
python -m server.server
```

In two additional terminals, from the same root:

```sh
python -m client.client alice
python -m client.client bob
```

Type a message to send a protected ping and receive a protected pong. Type `quit` to request a protected disconnect and wait up to three seconds for goodbye. Stop the server with Ctrl+C. Run a second Alice client to test duplicate-login rejection. Credentials are generated locally, not included in this archive. Restart the server after provisioning additional users. Never share private keys; only copy the relevant public keys to the server and each user's own private key to their client. The local demo uses one directory for convenience; the server code only loads public keys. Private PEMs are unencrypted for the lab; protect them with OS permissions (especially on Windows). Both key directories are ignored by Git.

## What changed

- `common/protocol.py`: unchanged Week 2 TCP framing.
- `common/crypto.py`: fixed 2048-bit MODP DH group, RSA-PSS signatures, fresh nonces, transcript-bound HMAC key derivation, directional encryption/MAC keys, HMAC counter-mode XOR encryption and encrypt-then-MAC frames. Header binds identity, direction, channel ID, sequence, IV and epoch (zero for control channel).
- `common/auth.py`: auth_init, auth_challenge, auth_proof, protected auth_success. Client signs both nonces, both shares and identity. Handshake is synchronous before the receiver thread starts, so only one reader owns the socket at a time.
- `server/users.py`: public-key registry and locked authenticated-user map; duplicate logins rejected.
- `server/server.py`: requires authentication before processing protected requests, cleans up sockets and identity records.
- `client/client.py`: loads private credential, authenticates, then uses the Week 2 independent receiver thread with protected frames.
- `generate_keys.py`: local pre-provisioning, refuses overwrites.

## Tests

```sh
python -m unittest discover -s tests -v
```

Tests exercise the real server handler over socket pairs: two users, valid login, duplicate login, wrong key, unknown user, protected ping/pong, disconnect/relogin, plaintext rejection, tampering, reflection, replay and out-of-order frames. Also manually run the TCP CLI commands above.

## Limitations and next steps

This is an educational protocol, not production cryptography. The proposal assumes the legitimate server; no independent server identity verification is implemented, so server impersonation remains possible. Handshake sockets have a 15-second per-operation timeout; authenticated idle sockets have no timeout or heartbeat. Blocking console input may require Enter after a remote disconnect. Invalid frames close the connection; pre-auth failures generally close without detailed client errors. No resource-exhaustion hardening or formal security audit. Loopback only by default. User discovery and conversation coordination are Week 4; direct P2P, peer key exchange, protected chat and migration remain future work. READY currently means authenticated and connected, not a complete availability state machine.

## Week 4 — User discovery and coordination

Week 3 authentication and protected control frames are unchanged. After login, use:

- `users`: list other authenticated users and availability.
- `chat bob`: invite Bob (both users reserved while pending).
- `accept alice` / `reject alice`: respond to Alice's invitation.
- `end`: cancel a pending invitation or end a coordinated session.
- `ping hello`: test protected control communication.
- `quit`: disconnect and release reservations/session state.

Both users receive the same UUID on acceptance. Multiple disjoint pairs are supported. No peer sockets, tickets, peer authentication or chat payloads are implemented yet. State is in memory. Pending invitations do not expire automatically; use `end`. Server writes are serialized under a global lock for ordering, so a slow reader can stall other users; suitable for local demonstration only. Week 3 server-trust and course-specific cryptography limitations remain. Do not commit private keys. Next: Week 5 direct peer connectivity, endpoint coordination and ticket integration as required by the proposal.

Run `python -m unittest discover -s tests -v` for Week 3 regression and Week 4 integration tests. For manual testing, start server and Alice/Bob as before, run `users`, invite Bob, reject, invite again, accept, verify matching IDs, then `end` and verify availability. Try disconnecting during a pending invitation or session. Generate additional users before starting the server to test simultaneous pairs.
