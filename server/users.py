from pathlib import Path
from threading import Lock
from server.coordination import Coordination
from cryptography.hazmat.primitives import serialization

ROOT=Path(__file__).resolve().parents[1]
class Users:
    def __init__(self):
        self.public_keys={p.stem:serialization.load_pem_public_key(p.read_bytes()) for p in (ROOT/'keys/public').glob('*.pem')}
        self.active={}
        self.lock=Lock()
        self.channels={}
        self.coordination=Coordination()
    def claim(self,user,sock):
        with self.lock:
            if user in self.active: return False
            self.active[user]=sock
            return True
    def release(self,user,sock):
        with self.lock:
            if self.active.get(user) is sock: del self.active[user]

    def deliver(self, user, message):
        # Caller holds lock: serialize sealing AND socket writes, including notifications.
        from common.protocol import send_message
        import socket
        if user not in self.channels: return
        sock = self.active[user]
        try:
            send_message(sock, self.channels[user].seal(message))
        except Exception:
            try: sock.shutdown(socket.SHUT_RDWR)
            except OSError: pass

    def dispatch(self, user, sock, message):
        with self.lock:
            if self.active.get(user) is not sock: return
            for target, reply in self.coordination.handle(user, message, self.active):
                self.deliver(target, reply)

    def disconnect(self, user, sock):
        with self.lock:
            if self.active.get(user) is not sock: return
            del self.active[user]
            self.channels.pop(user, None)
            for target, reply in self.coordination.cleanup(user):
                self.deliver(target, reply)