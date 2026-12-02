"""Shared length-prefixed JSON protocol helpers"""

import json
import socket
import struct

HEADER_SIZE = 4
MAX_MESSAGE_SIZE = 1_000_000  # 1 MB safety limit

def send_message(sock: socket.socket, message: dict) -> None:
    """Serialize a dictionary as JSON and send it with a 4-byte length prefix."""
    encoded = json.dumps(message, separators=(",", ":")).encode("utf-8")
    if len(encoded) > MAX_MESSAGE_SIZE:
        raise ValueError("Message exceeds maximum allowed size")

    header = struct.pack("!I", len(encoded))
    sock.sendall(header + encoded)

def _recv_exact(sock: socket.socket, size: int) -> bytes | None:
    """Read exactly size bytes. Return None if the peer closes cleanly first."""
    chunks = []
    remaining = size

    while remaining:
        chunk = sock.recv(remaining)
        if not chunk:
            if not chunks:
                return None
            raise ConnectionError("Peer disconnected during an incomplete message")
        chunks.append(chunk)
        remaining -= len(chunk)

    return b"".join(chunks)

def receive_message(sock: socket.socket) -> dict | None:
    """Receive one length-prefixed JSON dictionary."""
    header = _recv_exact(sock, HEADER_SIZE)
    if header is None:
        return None

    (message_size,) = struct.unpack("!I", header)
    if message_size <= 0 or message_size > MAX_MESSAGE_SIZE:
        raise ValueError(f"Invalid message size: {message_size}")

    body = _recv_exact(sock, message_size)
    if body is None:
        raise ConnectionError("Peer disconnected before message body was received")

    message = json.loads(body.decode("utf-8"))
    if not isinstance(message, dict):
        raise ValueError("Protocol messages must be JSON objects")
    return message