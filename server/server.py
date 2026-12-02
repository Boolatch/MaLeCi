import socket
import threading
from common.protocol import send_message, receive_message

HOST = "127.0.0.1"
PORT = 65432
active_clients = set()
clients_lock = threading.Lock()
server_running = threading.Event()

def handle_client(client_socket, address):
    print(f"[+] Client connected: {address}")
    with clients_lock:
        active_clients.add(client_socket)
    try:
        send_message(client_socket, {"type": "welcome", "payload": {"message": "Welcome to the Week 2 server."}})
        while server_running.is_set():
            message = receive_message(client_socket)
            if message is None:
                print(f"[-] Client disconnected: {address}")
                break
            message_type = message.get("type")
            payload = message.get("payload", {})
            print(f"[{address}] {message}")
            if message_type == "ping":
                send_message(client_socket, {"type": "pong", "payload": payload})
            elif message_type == "disconnect":
                send_message(client_socket, {"type": "goodbye", "payload": {"message": "Connection closing."}})
                break
            else:
                send_message(client_socket, {"type": "echo", "payload": {"received": message}})
    except (ConnectionError, OSError) as error:
        print(f"[!] Connection problem with {address}: {error}")
    except Exception as error:
        print(f"[!] Error handling {address}: {error}")
    finally:
        with clients_lock:
            active_clients.discard(client_socket)
        try:
            client_socket.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        client_socket.close()
        print(f"[*] Handler finished for {address}")

def start_server():
    server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server_running.set()
    try:
        server_socket.bind((HOST, PORT))
        server_socket.listen()
        server_socket.settimeout(1.0)
        print(f"[*] Server listening on {HOST}:{PORT}")
        print("[*] Press Ctrl+C to stop.")
        while server_running.is_set():
            try:
                client_socket, address = server_socket.accept()
            except socket.timeout:
                continue
            thread = threading.Thread(target=handle_client, args=(client_socket, address), daemon=True)
            thread.start()
    except KeyboardInterrupt:
        print("\n[*] Shutting down server...")
    finally:
        server_running.clear()
        server_socket.close()
        with clients_lock:
            clients_to_close = list(active_clients)
        for client_socket in clients_to_close:
            try:
                client_socket.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                client_socket.close()
            except OSError:
                pass
        print("[*] Server stopped.")

if __name__ == "__main__":
    start_server()