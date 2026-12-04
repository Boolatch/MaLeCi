import socket
import threading
from common.protocol import send_message, receive_message
from common.auth import server_auth
from server.users import Users
HOST='127.0.0.1'; PORT=65432
active_clients=set(); clients_lock=threading.Lock(); server_running=threading.Event()

def handle_client(sock,address,users):
    user=None
    try:
        sock.settimeout(15)
        user,channel=server_auth(sock,users)
        with users.lock:
            if user in users.active:
                send_message(sock,channel.seal({'type':'auth_error','message':'Account already connected'})); return
            send_message(sock,channel.seal({'type':'auth_success','message':'Authenticated; READY'}))
            users.active[user]=sock
            users.channels[user]=channel
        sock.settimeout(None)
        print(f'[+] {user} authenticated from {address}',flush=True)
        while server_running.is_set():
            frame=receive_message(sock)
            if frame is None: break
            message=channel.open(frame)
            kind=message.get('type')
            if kind=='ping':
                with users.lock: users.deliver(user, {'type':'pong','payload':message.get('payload',{})})
            elif kind=='disconnect':
                with users.lock: users.deliver(user, {'type':'goodbye','payload':{'message':'Connection closing'}})
                break
            else: users.dispatch(user,sock,message)
    except Exception as exc:
        print(f'[!] Rejected/closed {address}: {type(exc).__name__}',flush=True)
    finally:
        if user is not None: users.disconnect(user,sock)
        with clients_lock: active_clients.discard(sock)
        try: sock.shutdown(socket.SHUT_RDWR)
        except OSError: pass
        sock.close()

def start_server():
    users=Users()
    if not users.public_keys: raise SystemExit('Run generate_keys.py first')
    server_running.set()
    with socket.socket() as listener:
        listener.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        listener.bind((HOST,PORT)); listener.listen(); listener.settimeout(1)
        print(f'[*] Listening on {HOST}:{PORT}',flush=True)
        try:
            while server_running.is_set():
                try: sock,address=listener.accept()
                except socket.timeout: continue
                with clients_lock: active_clients.add(sock)
                threading.Thread(target=handle_client,args=(sock,address,users),daemon=True).start()
        except KeyboardInterrupt: pass
        finally:
            server_running.clear()
            with clients_lock: sockets=list(active_clients)
            for sock in sockets:
                try: sock.shutdown(socket.SHUT_RDWR)
                except OSError: pass
                sock.close()
if __name__=='__main__': start_server()