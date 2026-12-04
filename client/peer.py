"""Week 5 loopback transport only: session IDs are not authentication."""
import socket
import threading
import time
from common.protocol import send_message, receive_message

class Peer:
    def __init__(self, user, failed, output=print):
        self.user, self.failed, self.output = user, failed, output
        self.listener = socket.socket()
        self.listener.bind(('127.0.0.1', 0))
        self.listener.listen(8)
        self.listener.settimeout(.25)
        self.port = self.listener.getsockname()[1]
        self.lock = threading.RLock()
        self.ticket = None
        self.conn = None
        self.closed = False
        threading.Thread(target=self.accept_loop, daemon=True).start()

    def start(self, ticket):
        self.end()
        with self.lock: self.ticket = dict(ticket)
        threading.Thread(target=self.setup, args=(self.ticket,), daemon=True).start()

    def setup(self, ticket):
        if ticket['role'] == 'responder':
            for _ in range(100):
                with self.lock:
                    if self.ticket is not ticket or self.conn is not None: return
                time.sleep(.1)
            self.failure(ticket)
            return
        for _ in range(10):
            with self.lock:
                if self.ticket is not ticket: return
            sock = None
            try:
                sock = socket.create_connection((ticket['host'], ticket['port']), timeout=1)
                send_message(sock, {'type':'peer_hello','session_id':ticket['session_id'],'user':self.user})
                reply = receive_message(sock)
                if reply != {'type':'peer_ack','session_id':ticket['session_id'],'user':ticket['user']}: raise ValueError('Unexpected peer reply')
                self.attach(sock, ticket)
                return
            except Exception:
                if sock: sock.close()
                time.sleep(.2)
        self.failure(ticket)

    def accept_loop(self):
        while not self.closed:
            try: sock, _ = self.listener.accept()
            except socket.timeout: continue
            except OSError: return
            try:
                sock.settimeout(2)
                hello = receive_message(sock)
                with self.lock:
                    t = self.ticket
                    if not t or t['role'] != 'responder' or self.conn or hello != {'type':'peer_hello','session_id':t['session_id'],'user':t['user']}: raise ValueError('Unexpected peer')
                    send_message(sock, {'type':'peer_ack','session_id':t['session_id'],'user':self.user})
                    self.attach(sock,t)
            except Exception: sock.close()

    def attach(self, sock, ticket):
        with self.lock:
            if self.ticket is not ticket or self.conn is not None:
                sock.close(); return
            sock.settimeout(None)
            self.conn = sock
            self.output('[Peer] Direct connection ready (UNENCRYPTED TEST ONLY)')
            threading.Thread(target=self.receive, args=(sock,ticket), daemon=True).start()

    def receive(self, sock, ticket):
        try:
            while True:
                msg = receive_message(sock)
                if msg is None: break
                if msg.get('type') != 'test_message' or msg.get('session_id') != ticket['session_id'] or not isinstance(msg.get('text'),str): break
                self.output(f"[Peer {ticket['user']}] {msg['text']!r}")
        except Exception: pass
        finally: self.failure(ticket)

    def send(self, text):
        with self.lock:
            if not self.conn: self.output('[!] No direct connection'); return
            t = self.ticket
            try: send_message(self.conn, {'type':'test_message','session_id':t['session_id'],'text':text})
            except Exception: self.failure(t)

    def failure(self, ticket):
        with self.lock:
            if self.ticket is not ticket: return
            self.end()
        self.output('[Peer] Connection ended or failed')
        self.failed(ticket['session_id'])

    def end(self):
        with self.lock:
            self.ticket = None
            sock, self.conn = self.conn, None
            if sock:
                try: sock.shutdown(socket.SHUT_RDWR)
                except OSError: pass
                sock.close()

    def close(self):
        self.closed = True
        self.end()
        self.listener.close()
