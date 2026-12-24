"""
JSON 协议网络模块：与 my_network.py 接口兼容，使用 JSON 替代 pickle。
供 Dart/Flutter 客户端与 Python 服务端联调使用。
"""
import json
import struct
import socket
from socketserver import ThreadingTCPServer
from typing import Any

from core.serialize import serialize, deserialize

class ReusableTCPServer(ThreadingTCPServer):
    allow_reuse_address = True
    allow_reuse_port = True

def send_data_to_socket(data: Any, sock: socket.socket, timeout: float | None = None):
    """
    发送数据，格式：4 字节长度头（小端 int）+ JSON 编码的 body。
    """
    serialized = serialize(data)
    body = json.dumps(serialized, ensure_ascii=False).encode("utf-8")
    header = struct.pack("<i", len(body))  # 小端序，与 Python struct 'i' 在 x86 上一致
    try:
        sock.settimeout(timeout)
        sock.sendall(header)
        sock.sendall(body)
    except socket.timeout:
        raise TimeoutError(f"Send data timed out after {timeout} seconds")


def recv_data_from_socket(sock: socket.socket, timeout: float | None = None) -> Any:
    """
    接收数据，格式：先读 4 字节的长度，再读 body 并 JSON 解析。
    """
    HEADER_LEN = 4

    try:
        def recv_bytes(length: int):
            bytes = b""
            while len(bytes) < length:
                chunk = sock.recv(length - len(bytes))
                if not chunk:
                    raise ConnectionError("Connection closed while reading")
                bytes += chunk
            return bytes
        
        sock.settimeout(timeout)
        header_bytes = recv_bytes(HEADER_LEN)
        body_len = struct.unpack("<i", header_bytes)[0]
        if body_len < 0 or body_len > 1024 * 1024 * 10:
            raise ValueError(f"Invalid body length: {body_len}")
        body_bytes = recv_bytes(body_len)
    except socket.timeout:
        raise TimeoutError(f"Receive data timed out after {timeout} seconds")
    
    parsed = json.loads(body_bytes.decode("utf-8"))
    return deserialize(parsed)
