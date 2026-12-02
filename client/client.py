import socket
import threading
from common.protocol import send_message, receive_message

HOST = "127.0.0.1"
PORT = 65432
stop_event = threading.Event()

def listen_for_server(sock):
    """Receive messages independently of the user's input."""
    try:
        while not stop_event.is_set():
            message = receive_message(sock)
            if message is None:
                print("\n[!] Server connection closed.")
                stop_event.set()
                break
            message_type = message.get("type")
            payload = message.get("payload", {})
            if message_type == "welcome":
                print(f"[*] {payload.get('message', 'Connected.')}")
            elif message_type == "pong":
                print(f"\n[Server] Pong: {payload}")
            elif message_type == "echo":
                print(f"\n[Server] Echo: {payload}")
            elif message_type == "goodbye":
                print(f"\n[Server] {payload.get('message', 'Goodbye.')}")
            else:
                print(f"\n[Server] Received: {message}")
    except (ConnectionError, OSError) as error:
        if not stop_event.is_set():
            print(f"\n[!] Receive error: {error}")
    except Exception as error:
        if not stop_event.is_set():
            print(f"\n[!] Unexpected receive error: {error}")
    finally:
        stop_event.set()

def start_client():
    client_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        client_socket.connect((HOST, PORT))
        print(f"[*] Connected to {HOST}:{PORT}")
        receiver = threading.Thread(target=listen_for_server, args=(client_socket,), daemon=True)
        receiver.start()
        while not stop_event.is_set():
            try:
                text = input("Message (or 'quit'): ")
            except (EOFError, KeyboardInterrupt):
                text = "quit"
            if stop_event.is_set():
                break
            if text.lower() == "quit":
                try:
                    send_message(client_socket, {"type": "disconnect", "payload": {}})
                except OSError:
                    pass
                break
            try:
                send_message(client_socket, {"type": "ping", "payload": {"text": text}})
            except (ConnectionError, OSError) as error:
                print(f"[!] Could not send message: {error}")
                break
    except ConnectionRefusedError:
        print("[!] Server unavailable. Please ensure it is running.")
    except OSError as error:
        print(f"[!] Networking error: {error}")
    finally:
        stop_event.set()
        try:
            client_socket.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        client_socket.close()
        print("[*] Client closed.")

if __name__ == "__main__":
    start_client()
