import socket
import threading
import time
import unittest
from cryptography.hazmat.primitives.asymmetric import rsa
from common import crypto as c
from common.p2p import p2p_initiator_handshake, p2p_responder_handshake
from common.protocol import send_message, receive_message
from client.client import PeerState


class P2PAndMTDTests(unittest.TestCase):
    def setUp(self):
        self.keys = {
            u: rsa.generate_private_key(public_exponent=65537, key_size=2048)
            for u in ('alice', 'bob', 'eve')
        }
        self.pubs = {u: k.public_key() for u, k in self.keys.items()}

    def test_p2p_handshake_and_impersonation_rejection(self):
        sid = 'sess-demo-001'
        s1, s2 = socket.socketpair()
        s1.settimeout(5); s2.settimeout(5)
        res = {}

        def responder():
            res['bob'] = p2p_responder_handshake(s2, sid, 'bob', 'alice', self.keys['bob'], self.pubs['alice'])

        t = threading.Thread(target=responder)
        t.start()
        alice_ch = p2p_initiator_handshake(s1, sid, 'alice', 'bob', self.keys['alice'], self.pubs['bob'])
        t.join(5)
        bob_ch = res['bob']

        # Confidentiality: plaintext does not appear in wire frame
        secret_text = 'top-secret-direct-payload'
        frame = alice_ch.seal({'type': 'chat_msg', 'text': secret_text})
        self.assertNotIn(secret_text, str(frame))

        # Integrity: tampering rejected
        tampered = {**frame, 'ciphertext': c.b64(b'forged')}
        with self.assertRaises(ValueError):
            bob_ch.open(tampered)

        # Valid delivery
        self.assertEqual(bob_ch.open(frame), {'type': 'chat_msg', 'text': secret_text})

        # Freshness: replay and out-of-order rejected
        with self.assertRaises(ValueError):
            bob_ch.open(frame)
        f2 = alice_ch.seal({'type': 'chat_msg', 'text': 'msg2'})
        f3 = alice_ch.seal({'type': 'chat_msg', 'text': 'msg3'})
        with self.assertRaises(ValueError):
            bob_ch.open(f3)
        self.assertEqual(bob_ch.open(f2)['text'], 'msg2')
        self.assertEqual(bob_ch.open(f3)['text'], 'msg3')
        s1.close(); s2.close()

        # Impersonation: Eve signs with Eve's key claiming to be Alice -> Bob rejects
        s3, s4 = socket.socketpair()
        s3.settimeout(5); s4.settimeout(5)
        err = {}

        def responder_rejects():
            try:
                p2p_responder_handshake(s4, sid, 'bob', 'alice', self.keys['bob'], self.pubs['alice'])
            except Exception as exc:
                err['bob'] = exc

        t2 = threading.Thread(target=responder_rejects)
        t2.start()
        with self.assertRaises(Exception):
            p2p_initiator_handshake(s3, sid, 'alice', 'bob', self.keys['eve'], self.pubs['bob'])
        t2.join(5)
        self.assertIn('bob', err)
        s3.close(); s4.close()

    def test_mtd_manual_and_risk_responsive_migration(self):
        alice = PeerState('alice', self.keys['alice'])
        bob = PeerState('bob', self.keys['bob'])
        alice.load_peer_key = lambda p: self.pubs[p]
        bob.load_peer_key = lambda p: self.pubs[p]

        try:
            host, port0 = bob.prepare_listener()
            sid = 'mtd-session-001'
            bob.start_p2p({'session_id': sid, 'user': 'alice', 'role': 'listener'})
            alice.start_p2p({'session_id': sid, 'user': 'bob', 'role': 'initiator', 'host': host, 'port': port0})

            deadline = time.monotonic() + 5
            while (alice.channel is None or bob.channel is None) and time.monotonic() < deadline:
                time.sleep(0.05)
            self.assertIsNotNone(alice.channel)
            self.assertIsNotNone(bob.channel)
            self.assertEqual(bob.channel.epoch, 0)

            # 1. Manual migration (epoch 0 -> 1)
            bob.initiate_migration(reason='manual')
            deadline = time.monotonic() + 5
            while (alice.channel.epoch != 1 or bob.channel.epoch != 1) and time.monotonic() < deadline:
                time.sleep(0.05)
            self.assertEqual(alice.channel.epoch, 1)
            self.assertEqual(bob.channel.epoch, 1)
            port1 = bob.listener.getsockname()[1]
            self.assertNotEqual(port0, port1)

            # Old endpoint port0 must be retired (connection refused)
            with self.assertRaises(OSError):
                socket.create_connection((host, port0), timeout=1)

            # 2. Normal activity (1 probe < threshold 3) -> stays at epoch 1
            bob.last_migration = 0.0  # clear cooldown for fast unit test
            s = socket.create_connection((host, port1), timeout=2)
            s.close()
            time.sleep(0.3)
            self.assertEqual(bob.channel.epoch, 1)

            # 3. Abnormal activity (2 more probes -> hits threshold 3) -> auto-migrates to epoch 2
            for _ in range(2):
                s = socket.create_connection((host, port1), timeout=2)
                s.close()
            deadline = time.monotonic() + 5
            while (alice.channel.epoch != 2 or bob.channel.epoch != 2) and time.monotonic() < deadline:
                time.sleep(0.05)
            self.assertEqual(alice.channel.epoch, 2)
            self.assertEqual(bob.channel.epoch, 2)
            port2 = bob.listener.getsockname()[1]
            self.assertNotEqual(port1, port2)

            # Old endpoint port1 must be retired
            with self.assertRaises(OSError):
                socket.create_connection((host, port1), timeout=1)
        finally:
            alice.close_chat(notify_peer=False)
            bob.close_chat(notify_peer=False)


if __name__ == '__main__':
    unittest.main()