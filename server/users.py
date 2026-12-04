from pathlib import Path
from threading import Lock
from cryptography.hazmat.primitives import serialization

ROOT=Path(__file__).resolve().parents[1]
class Users:
    def __init__(self):
        self.public_keys={p.stem:serialization.load_pem_public_key(p.read_bytes()) for p in (ROOT/'keys/public').glob('*.pem')}
        self.active={}
        self.lock=Lock()
    def claim(self,user,sock):
        with self.lock:
            if user in self.active: return False
            self.active[user]=sock
            return True
    def release(self,user,sock):
        with self.lock:
            if self.active.get(user) is sock: del self.active[user]
