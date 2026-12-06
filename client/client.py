import argparse
import random
import socket
import threading
import time
from collections import deque
from pathlib import Path
from cryptography.hazmat.primitives import serialization
from common.auth import client_auth
from common.p2p import p2p_initiator_handshake, p2p_responder_handshake
from common.protocol import send_message, receive_message

HOST = '127.0.0.1'
PORT = 65432
ROOT = Path(__file__).resolve().parents[1]

RISK_WINDOW_SEC = 10.0
RISK_THRESHOLD = 3
MIGRATION_COOLDOWN_SEC = 3.0


class PeerState:
    def __init__(self, my_user, my_key):
        self.my_user = my_user
        self.my_key = my_key
        self.lock = threading.Lock()
        self.listener = None
        self.listener_id = 0
        self.sock = None
        self.conn_id = 0
        self.channel = None
        self.peer = None
        self.session_id = None
        self.migrating = False
        self.last_migration = 0.0
        self.risk_events = deque()

    def load_peer_key(self, peer):
        path = ROOT / 'keys/public' / f'{peer}.pem'
        if not path.exists():
            raise ValueError(f'Missing public key for {peer}')
        return serialization.load_pem_public_key(path.read_bytes())

    def _bind_listener(self, timeout=15):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind((HOST, 0))
        s.listen(8)
        s.settimeout(timeout)
        return s

    def prepare_listener(self):
        with self.lock:
            self._close_listener_locked()
            self.listener = self._bind_listener(timeout=15)
            self.listener_id += 1
            return self.listener.getsockname()

    def _close_listener_locked(self):
        if self.listener is not None:
            try:
                self.listener.close()
            except OSError:
                pass
            self.listener = None

    def close_chat(self, notify_peer=False):
        with self.lock:
            self.conn_id += 1
            self.listener_id += 1
            if notify_peer and self.sock and self.channel:
                try:
                    send_message(self.sock, self.channel.seal({'type': 'chat_end'}))
                except Exception:
                    pass
            if self.sock is not None:
                try:
                    self.sock.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                try:
                    self.sock.close()
                except OSError:
                    pass
                self.sock = None
            self._close_listener_locked()
            self.channel = None
            self.peer = None
            self.session_id = None
            self.migrating = False
            self.risk_events.clear()

    def send_chat(self, text):
        with self.lock:
            if not self.sock or not self.channel:
                print('[!] No active direct chat session.')
                return
            send_message(self.sock, self.channel.seal({'type': 'chat_msg', 'text': text}))

    def start_p2p(self, payload):
        sid = payload['session_id']
        peer = payload['user']
        role = payload.get('role')
        threading.Thread(
            target=self._run_p2p,
            args=(sid, peer, role, payload.get('host'), payload.get('port')),
            daemon=True,
        ).start()

    def _start_risk_monitor(self, listener, lid):
        listener.settimeout(1.0)
        threading.Thread(target=self._risk_monitor_loop, args=(listener, lid), daemon=True).start()

    def _risk_monitor_loop(self, listener, lid):
        """Monitor active exposed endpoint for unexpected/unwanted connection attempts."""
        while True:
            with self.lock:
                if self.listener_id != lid or self.listener is not listener:
                    return
            try:
                rogue_sock, addr = listener.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            try:
                rogue_sock.close()
            except OSError:
                pass

            now = time.monotonic()
            trigger = False
            with self.lock:
                if self.listener_id != lid or self.channel is None:
                    return
                self.risk_events.append(now)
                while self.risk_events and now - self.risk_events[0] > RISK_WINDOW_SEC:
                    self.risk_events.popleft()
                count = len(self.risk_events)
                print(f'\n[MTD] Unwanted connection attempt from {addr} ({count}/{RISK_THRESHOLD} in {int(RISK_WINDOW_SEC)}s)', flush=True)
                if count >= RISK_THRESHOLD and not self.migrating and (now - self.last_migration >= MIGRATION_COOLDOWN_SEC):
                    trigger = True
            if trigger:
                self.initiate_migration(reason='abnormal_endpoint_activity')

    def _run_p2p(self, sid, peer, role, host, port):
        try:
            peer_pub = self.load_peer_key(peer)
            if role == 'listener':
                with self.lock:
                    listener = self.listener
                    lid = self.listener_id
                if listener is None:
                    raise RuntimeError('No listener socket prepared')
                sock, addr = listener.accept()
                sock.settimeout(15)
                channel = p2p_responder_handshake(sock, sid, self.my_user, peer, self.my_key, peer_pub)
                endpoint_port = listener.getsockname()[1]
            else:
                sock = socket.create_connection((host, port), timeout=15)
                channel = p2p_initiator_handshake(sock, sid, self.my_user, peer, self.my_key, peer_pub)
                listener = None
                lid = None
                endpoint_port = port

            sock.settimeout(None)
            with self.lock:
                self.conn_id += 1
                cid = self.conn_id
                self.sock = sock
                self.channel = channel
                self.peer = peer
                self.session_id = sid
                self.last_migration = time.monotonic()
            if listener is not None:
                self._start_risk_monitor(listener, lid)
                print(f'\n[+] Direct secure chat established with {peer} (session {sid[:8]}..., active endpoint {HOST}:{endpoint_port}). Use: msg <text> | migrate', flush=True)
            else:
                print(f'\n[+] Direct secure chat established with {peer} (session {sid[:8]}..., peer endpoint {host}:{endpoint_port}). Use: msg <text> | migrate', flush=True)

            self._recv_loop(sock, cid, peer)
        except Exception as exc:
            print(f'\n[!] Direct chat error ({peer}): {exc}', flush=True)
            self.close_chat(notify_peer=False)

    def _recv_loop(self, sock, cid, peer):
        try:
            while True:
                frame = receive_message(sock)
                if frame is None:
                    break
                with self.lock:
                    if self.conn_id != cid or self.channel is None:
                        return
                    ch = self.channel
                msg = ch.open(frame)
                kind = msg.get('type')
                if kind == 'chat_msg':
                    print(f'\n[{peer}] {msg.get("text", "")}', flush=True)
                elif kind == 'mtd_migrate':
                    self._handle_peer_migration(msg)
                    return
                elif kind == 'chat_end':
                    print(f'\n[*] {peer} ended the direct chat.', flush=True)
                    break
        except Exception as exc:
            with self.lock:
                if self.conn_id != cid:
                    return
            print(f'\n[!] Direct chat error ({peer}): {exc}', flush=True)
        finally:
            with self.lock:
                still_current = (self.conn_id == cid)
            if still_current:
                self.close_chat(notify_peer=False)

    def initiate_migration(self, reason='manual'):
        """Move active conversation to a new ephemeral endpoint via encrypted C2C handoff."""
        with self.lock:
            if not self.sock or not self.channel or not self.session_id:
                print('[!] No active direct chat session to migrate.')
                return
            if self.migrating:
                return
            self.migrating = True
            old_sock = self.sock
            old_listener = self.listener
            sid = self.session_id
            peer = self.peer
            next_epoch = self.channel.epoch + 1
            token = random.randbytes(16).hex()
            new_listener = self._bind_listener(timeout=10)
            new_host, new_port = new_listener.getsockname()
            print(f'\n[MTD] Initiating migration ({reason}) -> new endpoint {new_host}:{new_port} (epoch {next_epoch})', flush=True)
            try:
                send_message(old_sock, self.channel.seal({
                    'type': 'mtd_migrate',
                    'host': new_host,
                    'port': new_port,
                    'epoch': next_epoch,
                    'token': token,
                    'reason': reason,
                }))
            except Exception as exc:
                new_listener.close()
                self.migrating = False
                print(f'\n[!] MTD migration notify failed: {exc}', flush=True)
                return

        threading.Thread(
            target=self._complete_migration_listener,
            args=(new_listener, old_sock, old_listener, sid, peer, next_epoch, token),
            daemon=True,
        ).start()

    def _complete_migration_listener(self, new_listener, old_sock, old_listener, sid, peer, next_epoch, token):
        try:
            new_sock, _ = new_listener.accept()
            new_sock.settimeout(10)
            with self.lock:
                if self.channel is None or self.session_id != sid:
                    new_sock.close()
                    new_listener.close()
                    return
                self.channel.advance_epoch()
                resume = self.channel.open(receive_message(new_sock))
                if (resume.get('type') != 'mtd_resume'
                        or resume.get('session_id') != sid
                        or resume.get('token') != token):
                    raise ValueError('Invalid MTD resume proof')
                send_message(new_sock, self.channel.seal({'type': 'mtd_resume_ack', 'session_id': sid}))

                self.conn_id += 1
                cid = self.conn_id
                self.listener_id += 1
                lid = self.listener_id
                self.sock = new_sock
                self.listener = new_listener
                self.migrating = False
                self.last_migration = time.monotonic()
                self.risk_events.clear()

            new_sock.settimeout(None)
            # Retire old endpoint and old data socket
            for s in (old_listener, old_sock):
                if s is not None:
                    try:
                        s.shutdown(socket.SHUT_RDWR)
                    except OSError:
                        pass
                    try:
                        s.close()
                    except OSError:
                        pass

            self._start_risk_monitor(new_listener, lid)
            print(f'\n[MTD] Migration complete! Active endpoint is now {HOST}:{new_listener.getsockname()[1]} (epoch {next_epoch}). Old endpoint retired.', flush=True)
            threading.Thread(target=self._recv_loop, args=(new_sock, cid, peer), daemon=True).start()
        except Exception as exc:
            print(f'\n[!] MTD migration failed: {exc}', flush=True)
            try:
                new_listener.close()
            except OSError:
                pass
            with self.lock:
                self.migrating = False

    def _handle_peer_migration(self, msg):
        """Follow peer to the successor endpoint announced inside the encrypted C2C channel."""
        new_host = msg['host']
        new_port = msg['port']
        next_epoch = msg['epoch']
        token = msg['token']
        reason = msg.get('reason', 'peer_request')

        with self.lock:
            old_sock = self.sock
            old_listener = self.listener
            sid = self.session_id
            peer = self.peer
            if self.channel is None or next_epoch != self.channel.epoch + 1:
                raise ValueError('Unexpected migration epoch')
            new_sock = socket.create_connection((new_host, new_port), timeout=10)
            self.channel.advance_epoch()
            send_message(new_sock, self.channel.seal({
                'type': 'mtd_resume',
                'session_id': sid,
                'token': token,
            }))
            ack = self.channel.open(receive_message(new_sock))
            if ack.get('type') != 'mtd_resume_ack' or ack.get('session_id') != sid:
                raise ValueError('Invalid MTD resume ack')

            self.conn_id += 1
            cid = self.conn_id
            self.listener_id += 1
            self.sock = new_sock
            self.listener = None
            self.last_migration = time.monotonic()
            self.risk_events.clear()

        new_sock.settimeout(None)
        for s in (old_listener, old_sock):
            if s is not None:
                try:
                    s.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                try:
                    s.close()
                except OSError:
                    pass

        print(f'\n[MTD] Followed {peer} to new endpoint {new_host}:{new_port} (epoch {next_epoch}, reason: {reason}).', flush=True)
        threading.Thread(target=self._recv_loop, args=(new_sock, cid, peer), daemon=True).start()


def listen_for_server(sock, channel, peer_state, stop):
    try:
        while not stop.is_set():
            frame = receive_message(sock)
            if frame is None:
                break
            message = channel.open(frame)
            print(f'\n[Server] {message}', flush=True)
            kind = message.get('type')
            if kind == 'session_started':
                peer_state.start_p2p(message['payload'])
            elif kind in ('session_ended', 'ended', 'request_cancelled', 'request_rejected'):
                peer_state.close_chat(notify_peer=False)
            elif kind == 'goodbye':
                break
    except Exception as exc:
        print(f'\n[!] Receive failed: {exc}')
    finally:
        peer_state.close_chat(notify_peer=False)
        stop.set()
        print('\n[*] Connection ended. Press Enter if prompted.')


def command(text, peer_state):
    parts = text.strip().split()
    if not parts:
        return None
    kind = parts[0].lower()
    if kind == 'msg':
        body = text.strip()[4:].strip()
        if not body:
            print('Usage: msg TEXT')
            return None
        peer_state.send_chat(body)
        return None
    if kind == 'migrate' and len(parts) == 1:
        peer_state.initiate_migration(reason='manual')
        return None
    if kind == 'accept':
        if len(parts) != 2:
            print('Usage: accept USER')
            return None
        host, port = peer_state.prepare_listener()
        return {'type': 'accept', 'payload': {'user': parts[1], 'host': host, 'port': port}}
    if kind in ('chat', 'reject'):
        if len(parts) != 2:
            print(f'Usage: {kind} USER')
            return None
        return {'type': kind, 'payload': {'user': parts[1]}}
    if kind == 'end' and len(parts) == 1:
        peer_state.close_chat(notify_peer=True)
        return {'type': 'end', 'payload': {}}
    if kind in ('users', 'quit') and len(parts) == 1:
        if kind == 'quit':
            peer_state.close_chat(notify_peer=True)
        return {'type': 'disconnect' if kind == 'quit' else kind, 'payload': {}}
    if kind == 'help':
        print('users | chat USER | accept USER | reject USER | msg TEXT | migrate | end | ping TEXT | quit')
        return None
    return {'type': 'ping', 'payload': {'text': text[5:] if kind == 'ping' and len(text) > 4 else text}}


def start_client(user):
    stop = threading.Event()
    try:
        if not user.isascii() or not user.isalnum():
            raise ValueError('Invalid user ID')
        key = serialization.load_pem_private_key((ROOT / 'keys/private' / f'{user}.pem').read_bytes(), password=None)
        peer_state = PeerState(user, key)
        with socket.create_connection((HOST, PORT), timeout=15) as sock:
            channel = client_auth(sock, user, key)
            sock.settimeout(None)
            print(f'[*] Authenticated as {user}; READY. Type help for commands.')
            receiver = threading.Thread(target=listen_for_server, args=(sock, channel, peer_state, stop), daemon=True)
            receiver.start()
            try:
                while not stop.is_set():
                    try:
                        text = input('Command: ')
                    except (EOFError, KeyboardInterrupt):
                        text = 'quit'
                    if stop.is_set():
                        break
                    message = command(text, peer_state)
                    if message is None:
                        continue
                    quitting = message['type'] == 'disconnect'
                    send_message(sock, channel.seal(message))
                    if quitting:
                        stop.wait(3)
                        break
            finally:
                peer_state.close_chat(notify_peer=False)
                stop.set()
                try:
                    sock.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                receiver.join(timeout=2)
    except Exception as exc:
        print(f'[!] Connection/authentication failed: {exc}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('user')
    start_client(parser.parse_args().user)