import socket
import threading
import unittest
from cryptography.hazmat.primitives.asymmetric import rsa
from common.auth import client_auth
from common.protocol import send_message, receive_message
from server import server as s
from server.users import Users

class CoordinationTests(unittest.TestCase):
    def test_workflow(self):
        users=Users(); names=('alice','bob','charlie','dave')
        keys={u:rsa.generate_private_key(public_exponent=65537,key_size=2048) for u in names}
        users.public_keys={u:k.public_key() for u,k in keys.items()}
        sockets={}; channels={}; threads=[]; s.server_running.set()
        def send(u,kind,peer=None):
            send_message(sockets[u],channels[u].seal({'type':kind,'payload':{} if peer is None else {'user':peer}}))
        def recv(u,kind):
            msg=channels[u].open(receive_message(sockets[u])); self.assertEqual(msg['type'],kind); return msg['payload']
        try:
            for u in names:
                a,b=socket.socketpair(); a.settimeout(5); sockets[u]=a
                t=threading.Thread(target=s.handle_client,args=(b,('test',0),users)); t.start(); threads.append(t)
                channels[u]=client_auth(a,u,keys[u])
            for u in names:
                send_message(sockets[u],channels[u].seal({'type':'register_peer','payload':{'port':12345}})); recv(u,'peer_registered')
            send('alice','users'); self.assertEqual(len(recv('alice','users')['users']),3)
            send('alice','chat','alice'); recv('alice','error')
            send('alice','chat','bob'); recv('alice','request_sent'); recv('bob','chat_request')
            send('charlie','chat','bob'); recv('charlie','error')
            send('bob','accept','charlie'); recv('bob','error')
            send('bob','reject','alice'); recv('bob','request_rejected'); recv('alice','request_rejected')
            send('alice','chat','bob'); recv('alice','request_sent'); recv('bob','chat_request')
            send('bob','accept','alice'); ticket_b=recv('bob','session_started'); ticket_a=recv('alice','session_started'); sid=ticket_b['session_id']; self.assertEqual(sid,ticket_a['session_id']); self.assertEqual(ticket_b['role'],'responder'); self.assertEqual(ticket_a['role'],'initiator'); self.assertEqual(ticket_a['port'],12345)
            send('charlie','chat','dave'); recv('charlie','request_sent'); recv('dave','chat_request')
            send('dave','accept','charlie'); sid2=recv('dave','session_started')['session_id']; self.assertEqual(sid2,recv('charlie','session_started')['session_id']); self.assertNotEqual(sid,sid2)
            send('alice','users'); self.assertTrue(all(x['status']=='busy' for x in recv('alice','users')['users']))
            send('alice','end'); recv('bob','session_ended'); recv('alice','ended')
            sockets['charlie'].close(); recv('dave','session_ended')
            send('alice','chat','bob'); recv('alice','request_sent'); recv('bob','chat_request')
            sockets['bob'].close(); recv('alice','request_cancelled')
            send('alice','users'); self.assertEqual(recv('alice','users')['users'],[{'user':'dave','status':'available'}])
        finally:
            for sock in sockets.values(): sock.close()
            for t in threads: t.join(5)
            s.server_running.clear()
        self.assertFalse(users.active); self.assertFalse(users.coordination.sessions); self.assertFalse(users.coordination.pending)
