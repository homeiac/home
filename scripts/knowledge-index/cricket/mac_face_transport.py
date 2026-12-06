"""Send bounded face work over the private SSH-forwarded Unix socket."""
import json
import socket

BRIDGE_SOCKET = '/run/household-video-face-mac/bridge.sock'
MAX_MESSAGE = 16 * 1024 * 1024


def encode(value: dict) -> bytes:
    """Frame one JSON message without retaining media on the Mac."""
    data = json.dumps(value,separators=(',',':')).encode()
    if len(data) >= MAX_MESSAGE:
        raise ValueError('mac_face_message_too_large')
    return data+b'\n'


def receive(stream) -> dict:
    """Require exactly one bounded message."""
    data = stream.readline(MAX_MESSAGE)
    if not data.endswith(b'\n'):
        raise ValueError('incomplete_mac_face_message')
    return json.loads(data)


def exchange(payload: dict) -> dict:
    """Require readback from the authenticated Darwin Daft worker."""
    try:
        with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as connection:
            connection.settimeout(45)
            connection.connect(BRIDGE_SOCKET)
            with connection.makefile('rwb') as stream:
                stream.write(encode(payload))
                stream.flush()
                result = receive(stream)
    except (OSError,ValueError) as error:
        raise RuntimeError('mac_face_transport_unavailable') from error
    if not result.get('ok') or result.get('platform')!='darwin' or result.get('engine')!='Daft':
        raise RuntimeError('mac_face_daft_execution_unavailable')
    return result


def request_mac(packets: list[dict]) -> list[dict]:
    return exchange({'packets':packets})['frames']
