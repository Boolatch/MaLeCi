import socket
import threading
import unittest
from cryptography.hazmat.primitives.asymmetric import rsa
from common import crypto as c
from common.auth import client_auth
from common.protocol import send_message, receive_message
from server import server as s
from server.users import Users

class Tests(unittest.TestCase):
    def test_frames(self):
        a,b=c.Channel(b'secret',b'context','alice'),c.Channel(b'secret',b'context','alice',True)
        frame=a.seal({'type':'ping'})
        bad={**frame,'ciphertext':c.b64(b'changed')}
        with self.assertRaises(ValueError): b.open(bad)
        with self.assertRaises(ValueError): a.open(frame)
        self.assertEqual(b.open(frame),{'type':'ping'})
        with self.assertRaises(ValueError): b.open(frame)
        second=a.seal({'type':'ping'}); third=a.seal({'type':'ping'})
        with self.assertRaises(ValueError): b.open(third)
        b.open(second); b.open(third)
    def test_connections(self):
        users=Users(); keys={u:rsa.generate_private_key(public_exponent=65537,key_size=2048) for u in ('alice','bob')}; users.public_keys={u:k.public_key() for u,k in keys.items()}
        s.server_running.set(); sockets=[]; threads=[]
        def connect(user,key):
            a,b=socket.socketpair(); a.settimeout(5); sockets.append(a)
            with s.clients_lock: s.active_clients.add(b)
            t=threading.Thread(target=s.handle_client,args=(b,('test',0),users)); t.start(); threads.append(t)
            return a,client_auth(a,user,key)
        try:
            a,ca=connect('alice',keys['alice']); b,cb=connect('bob',keys['bob'])
            with self.assertRaises(ValueError): connect('alice',keys['alice'])
            with self.assertRaises(ValueError): connect('alice',keys['bob'])
            with self.assertRaises(ValueError): connect('unknown',keys['bob'])
            for sock,ch in ((a,ca),(b,cb)):
                send_message(sock,ch.seal({'type':'ping','payload':{'text':'hello'}})); self.assertEqual(ch.open(receive_message(sock))['type'],'pong')
            send_message(a,ca.seal({'type':'disconnect'})); self.assertEqual(ca.open(receive_message(a))['type'],'goodbye')
            self.assertIsNone(receive_message(a))
            a2,ca2=connect('alice',keys['alice']); send_message(a2,{'type':'ping'}); self.assertIsNone(receive_message(a2))
        finally:
            for sock in sockets: sock.close()
            for t in threads: t.join(5)
            s.server_running.clear()
        self.assertFalse(users.active)
if __name__=='__main__': unittest.main()
