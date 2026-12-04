import argparse
from client.peer import Peer
import socket
import threading
from pathlib import Path
from cryptography.hazmat.primitives import serialization
from common.auth import client_auth
from common.protocol import send_message, receive_message
HOST='127.0.0.1'; PORT=65432
ROOT=Path(__file__).resolve().parents[1]

def listen_for_server(sock,channel,stop,peer):
    try:
        while not stop.is_set():
            frame=receive_message(sock)
            if frame is None: break
            message=channel.open(frame)
            print(f'\n[Server] {message}',flush=True)
            if message.get('type')=='session_started': peer.start(message['payload'])
            if message.get('type') in ('session_ended','ended'): peer.end()
            if message.get('type')=='goodbye': break
    except Exception as exc: print(f'\n[!] Receive failed: {exc}')
    finally:
        stop.set()
        peer.close()
        print('\n[*] Connection ended. Press Enter if prompted.')

def command(text):
    parts = text.strip().split()
    if not parts: return None
    kind = parts[0].lower()
    if kind in ('chat','accept','reject'):
        if len(parts) != 2:
            print(f'Usage: {kind} USER'); return None
        return {'type':kind,'payload':{'user':parts[1]}}
    if kind in ('users','end','quit') and len(parts)==1:
        return {'type':'disconnect' if kind=='quit' else kind,'payload':{}}
    if kind=='help':
        print('users | chat USER | accept USER | reject USER | say TEXT | end | ping TEXT | quit'); return None
    return {'type':'ping','payload':{'text':text[5:] if kind=='ping' and len(text)>4 else text}}

def start_client(user):
    stop=threading.Event()
    try:
        if not user.isascii() or not user.isalnum(): raise ValueError('Invalid user ID')
        key=serialization.load_pem_private_key((ROOT/'keys/private'/f'{user}.pem').read_bytes(),password=None)
        with socket.create_connection((HOST,PORT),timeout=15) as sock:
            channel=client_auth(sock,user,key)
            sock.settimeout(None)
            print(f'[*] Authenticated as {user}; READY. Type help for commands.')
            send_lock=threading.Lock()
            def control(message):
                with send_lock: send_message(sock,channel.seal(message))
            def failed(sid):
                try: control({'type':'end','payload':{'session_id':sid}})
                except Exception: stop.set()
            peer=Peer(user,failed)
            control({'type':'register_peer','payload':{'port':peer.port}})
            receiver=threading.Thread(target=listen_for_server,args=(sock,channel,stop,peer),daemon=True); receiver.start()
            try:
                while not stop.is_set():
                    try: text=input('Command: ')
                    except (EOFError,KeyboardInterrupt): text='quit'
                    if stop.is_set(): break
                    if text.startswith('say '):
                        peer.send(text[4:]); continue
                    message=command(text)
                    if message is None: continue
                    quitting=message['type']=='disconnect'
                    control(message)
                    if quitting:
                        stop.wait(3); break
            finally:
                stop.set()
                peer.close()
                try: sock.shutdown(socket.SHUT_RDWR)
                except OSError: pass
                receiver.join(timeout=2)
    except Exception as exc: print(f'[!] Connection/authentication failed: {exc}')
if __name__=='__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('user'); start_client(parser.parse_args().user)
