# Secure Instant Messaging with Moving-Target Defense (CS 6349)

A Python-based Instant Messaging (IM) application built for **CS 6349: Network Security** (Fall 2026). The system combines a central coordination server with direct, end-to-end secured client-to-client (C2C) messaging and Moving-Target Defense (MTD) for availability protection.

## Overview

- **Central Server (`server/`):** Authenticates users, tracks online availability, coordinates chat invitations, enforces one active session per user, and issues matching session identifiers (`session_id`). The server **never** relays chat messages and **never** learns client-to-client session keys.
- **Direct Client-to-Client Chat (`client/`, `common/p2p.py`):** Once a chat is accepted, clients establish a direct TCP connection, perform a mutual RSA-authenticated Diffie-Hellman key exchange bound to the `session_id`, and exchange protected short text messages directly.
- **Moving-Target Defense (MTD):** Active conversations can migrate to a new ephemeral TCP endpoint—either manually (`migrate`) or automatically when abnormal endpoint activity is detected (3+ unwanted connection attempts within 10 seconds)—while preserving the logical session and cryptographic state. Successor endpoint details are exchanged strictly inside the encrypted C2C channel to reduce tracking.

## Security Design Summary

In accordance with project constraints, **no TLS/SSL/SSH, no password authentication, no conventional symmetric/public-key encryption (AES, DES, ChaCha20, RSA encryption), and no CSPRNGs** are used. All security properties are constructed from the permitted building blocks:

- **Authentication:** Pre-provisioned 2048-bit RSA key pairs with RSA-PSS (SHA-256) challenge-response signatures over fresh nonces, DH shares, and identities (both Client-Server and mutual Client-Client).
- **Key Exchange & Derivation:** Ephemeral 2048-bit MODP Group 14 (RFC 3526) Diffie-Hellman with subgroup validation, followed by HKDF-style HMAC-SHA256 key derivation producing separate directional encryption and MAC keys.
- **Confidentiality:** Custom HMAC-SHA256 counter-mode XOR keystream encryption bound to the frame header and per-message IV.
- **Integrity:** Encrypt-then-MAC using HMAC-SHA256 over the canonical header and ciphertext.
- **Freshness & State:** Monotonic per-direction sequence numbers (`seq`), MTD `epoch` counters, and standard PRNG nonces/IVs (`random.randbytes`). Replayed, reflected, tampered, or out-of-order frames are rejected.

## Project Structure

MaLeCi/
├── client/
│   ├── __init__.py
│   └── client.py          # CLI client, P2P sockets, protected messaging, and MTD
├── common/
│   ├── __init__.py
│   ├── auth.py            # Client-Server authenticated DH handshake
│   ├── crypto.py          # DH, RSA-PSS, HMAC-XOR cipher, Encrypt-then-MAC Channel
│   ├── p2p.py             # Mutual Client-to-Client authenticated DH handshake
│   └── protocol.py        # 4-byte length-prefixed JSON TCP framing
├── server/
│   ├── __init__.py
│   ├── coordination.py    # User discovery, invitations, session IDs, endpoint handoff
│   ├── server.py          # Multi-threaded TCP server
│   └── users.py           # Public-key registry and active session/channel management
├── tests/
│   ├── test_week3.py      # C2S auth, replay, tamper, reflection, and frame tests
│   ├── test_week4.py      # Multi-pair coordination and disconnect cleanup tests
│   └── test_week8_demo.py # C2C mutual auth, impersonation, and manual/auto MTD tests
├── generate_keys.py       # Local RSA-2048 key provisioning script
├── requirements.txt       # Python dependencies
└── README.md

## Setup & Installation

Python 3.10+ is recommended. From the project root (`MaLeCi/`):

python -m pip install -r requirements.txt
python generate_keys.py alice bob charlie dave

> **Note:** `generate_keys.py` creates `keys/public/<user>.pem` and `keys/private/<user>.pem` and refuses to overwrite existing keys. Restart the server after provisioning new users.

## Running the Application

1. **Start the Server** (Terminal 1):
python -m server.server

The server listens on `127.0.0.1:65432` by default.

2. **Start Clients** (Terminals 2 & 3):
python -m client.client alice
python -m client.client bob

### Client Commands

| Command | Description |
| --- | --- |
| `users` | List other authenticated users and their status (`available` / `busy`). |
| `chat <user>` | Send a chat invitation to `<user>`. |
| `accept <user>` | Accept `<user>`'s invitation, open an ephemeral P2P listener, and establish a direct secure chat. |
| `reject <user>` | Reject `<user>`'s pending invitation. |
| `msg <text>` | Send an encrypted, integrity-protected direct message to the current peer (no server relay). |
| `migrate` | Manually trigger Moving-Target Defense migration to a new ephemeral endpoint (`epoch + 1`). |
| `end` | Gracefully terminate the active chat or cancel a pending invitation. |
| `ping <text>` | Send a protected ping over the Client-Server control channel. |
| `quit` | Cleanly close any active chat and disconnect from the server. |
| `help` | Display the list of available commands. |

## Running Automated Tests

Run the full regression, security, and MTD test suite:

python -m unittest discover -s tests -v

This verifies:

1. Valid C2S login, duplicate-login rejection, wrong-key/unknown-user rejection, plaintext rejection, tampering, reflection, replay, and out-of-order frames (`test_week3.py`).
2. User discovery, chat invites/rejections/acceptances, concurrent disjoint chat pairs, and disconnect cleanup (`test_week4.py`).
3. Direct C2C mutual authenticated DH, peer impersonation rejection, C2C confidentiality/integrity/freshness, manual MTD migration, risk-responsive auto-migration under abnormal traffic, and old-endpoint retirement (`test_week8_demo.py`).

## Manual MTD Demonstration

1. Start the server, `alice`, and `bob`, then run `chat bob` (Alice) and `accept alice` (Bob).
2. Exchange messages with `msg <text>` and confirm the server console prints no chat traffic.
3. Run `migrate` on either client to move the active session to a new port (`epoch 1`) and continue chatting. Note the new active endpoint port `<PORT>` printed by the migrating client.
4. **Normal Activity (No Migration):** In a separate terminal, send a single probe below the threshold (3 connections in 10s):
python -c "import socket; s=socket.create_connection(('127.0.0.1', <PORT>)); s.close()"

The client logs `(1/3 in 10s)` and does not migrate.
5. **Abnormal Activity (Auto-Migration):** Send 3 rapid unwanted connections:
python -c "import socket; [socket.create_connection(('127.0.0.1', <PORT>)).close() for _ in range(3)]"

The client automatically migrates to a fresh port (`epoch 2`), retires `<PORT>`, and preserves the active encrypted chat.

## Scope & Limitations

* Designed as an educational network security prototype for local/loopback demonstration (`127.0.0.1`).
* Per project specifications, clients assume they are connecting to the legitimate server (no CA/PKI or server certificate verification).
* NAT traversal, Internet-wide mobility, and defenses against global on-path traffic analysis or host-level bandwidth saturation are outside project scope.