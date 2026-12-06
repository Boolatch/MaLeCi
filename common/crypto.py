"""Course-specific cryptography, not a production secure transport."""
import base64
import hashlib
import hmac
import json
import random
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import dh, padding

# RFC 3526 group 14 (2048-bit MODP), fixed public parameters.
P = int('''FFFFFFFF FFFFFFFF C90FDAA2 2168C234 C4C6628B 80DC1CD1
29024E08 8A67CC74 020BBEA6 3B139B22 514A0879 8E3404DD
EF9519B3 CD3A431B 302B0A6D F25F1437 4FE1356D 6D51C245
E485B576 625E7EC6 F44C42E9 A637ED6B 0BFF5CB6 F406B7ED
EE386BFB 5A899FA5 AE9F2411 7C4B1FE6 49286651 ECE45B3D
C2007CB8 A163BF05 98DA4836 1C55D39A 69163FA8 FD24CF5F
83655D23 DCA3AD96 1C62F356 208552BB 9ED52907 7096966D
670C354E 4ABC9804 F1746C08 CA18217C 32905E46 2E36CE3B
E39E772C 180E8603 9B2783A2 EC07A28F B5C55DF0 6F4C52C9
DE2BCBF6 95581718 3995497C EA956AE5 15D22618 98FA0510
15728E5A 8AACAA68 FFFFFFFF FFFFFFFF'''.replace(' ', '').replace('\n',''),16)
PARAMS = dh.DHParameterNumbers(P, 2, (P-1)//2)

def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()

def b64(data): return base64.b64encode(data).decode('ascii')
def unb64(data): return base64.b64decode(data, validate=True)
def mac(key, data): return hmac.digest(key, data, 'sha256')
def nonce(): return b64(random.randbytes(32))
def ephemeral(): return PARAMS.parameters().generate_private_key()
def share(key): return format(key.public_key().public_numbers().y, 'x')
def shared(key, value):
    if not isinstance(value,str) or len(value)>512: raise ValueError('Invalid DH share')
    y = int(value,16)
    if not 2 <= y <= P-2 or pow(y,(P-1)//2,P)!=1: raise ValueError('Invalid DH share')
    return key.exchange(dh.DHPublicNumbers(y, PARAMS).public_key())
def transcript(user, cn, sn, x, y):
    if len(unb64(cn))!=32 or len(unb64(sn))!=32: raise ValueError('Invalid nonce')
    return canonical({'protocol':'secure-im-control-v1','user':user,'client_nonce':cn,'server_nonce':sn,'client_share':x,'server_share':y})
def pss(): return padding.PSS(mgf=padding.MGF1(hashes.SHA256()),salt_length=32)
def sign(key, data): return b64(key.sign(data,pss(),hashes.SHA256()))
def verify(key, signature, data): key.verify(unb64(signature),data,pss(),hashes.SHA256())

def derive(secret, context, domain='secure-im-control-v1', roles=('c2s', 's2c')):
    # HKDF extract/expand (one SHA-256 block per distinct label).
    salt = hashlib.sha256(context).digest()
    prk = mac(salt, secret)
    labels = (f'{roles[0]}-enc', f'{roles[0]}-mac', f'{roles[1]}-enc', f'{roles[1]}-mac')
    return {label: mac(prk, f'{domain}/{label}'.encode() + b'\x01') for label in labels}

def xor_stream(key, header, data):
    prefix = b'stream-v1\x00'+canonical(header)
    out = bytearray()
    for offset in range(0,len(data),32):
        block = mac(key,prefix+(offset//32).to_bytes(8,'big'))
        out.extend(a^b for a,b in zip(data[offset:offset+32],block))
    return bytes(out)

class Channel:
    """One writer and one reader per endpoint; independent directional counters."""
    def __init__(self, secret, context, user, server=False, domain='secure-im-control-v1', roles=('c2s', 's2c'), sid=None):
        self.keys = derive(secret, context, domain=domain, roles=roles)
        self.sid = sid if sid is not None else hashlib.sha256(context).hexdigest()
        self.user = user
        self.tx, self.rx = (roles[1], roles[0]) if server else (roles[0], roles[1])
        self.epoch = 0
        self.send_seq = self.recv_seq = 1

    def advance_epoch(self):
        """Increment MTD epoch and reset per-epoch sequence counters."""
        self.epoch += 1
        self.send_seq = 1
        self.recv_seq = 1

    def seal(self, message):
        header = {'session': self.sid, 'user': self.user, 'direction': self.tx, 'seq': self.send_seq, 'epoch': self.epoch, 'iv': nonce()}
        ciphertext = b64(xor_stream(self.keys[self.tx + '-enc'], header, canonical(message)))
        body = {'header': header, 'ciphertext': ciphertext}
        frame = {'type': 'protected', **body, 'tag': b64(mac(self.keys[self.tx + '-mac'], canonical(body)))}
        self.send_seq += 1
        return frame

    def open(self, frame):
        if set(frame) != {'type', 'header', 'ciphertext', 'tag'} or frame['type'] != 'protected':
            raise ValueError('Expected protected frame')
        header = frame['header']
        body = {'header': header, 'ciphertext': frame['ciphertext']}
        if not hmac.compare_digest(mac(self.keys[self.rx + '-mac'], canonical(body)), unb64(frame['tag'])):
            raise ValueError('Invalid MAC')
        if (set(header) != {'session', 'user', 'direction', 'seq', 'epoch', 'iv'}
                or header['session'] != self.sid
                or header['user'] != self.user
                or header['direction'] != self.rx
                or type(header['seq']) is not int
                or header['seq'] != self.recv_seq
                or type(header['epoch']) is not int
                or header['epoch'] != self.epoch
                or len(unb64(header['iv'])) != 32):
            raise ValueError('Invalid context or sequence')
        msg = json.loads(xor_stream(self.keys[self.rx + '-enc'], header, unb64(frame['ciphertext'])))
        if not isinstance(msg, dict):
            raise ValueError('Invalid payload')
        self.recv_seq += 1
        return msg
