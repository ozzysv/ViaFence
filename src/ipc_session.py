# ViaFence — GPL-3.0
"""Only connect to the editor that launched this action."""
import os
import time
from kipy import KiCad
from kipy.board import Board
from kipy.errors import ApiError, ConnectionError as IPCError
from kipy.proto.common import ApiStatusCode
from kipy.proto.common.types import DocumentType


def only_board(client):
    docs = client.get_open_documents(DocumentType.DOCTYPE_PCB)
    if len(docs) != 1:
        raise RuntimeError("Expected exactly one PCB in this KiCad instance. No changes made.")
    return Board(client._client, docs[0])


def connect_board():
    socket = os.environ.get("KICAD_API_SOCKET", "")
    token = os.environ.get("KICAD_API_TOKEN", "")
    if not socket.strip() or not token.strip():
        raise RuntimeError("Missing IPC session. Launch ViaFence from KiCad PCB Editor.")
    mismatches = refused = 0
    # Fresh clients can reach different listeners on a shared Windows pipe.
    # Retain rejected connections only during the initial handshake.
    rejected = []
    for delay in (0, .08, .18, .35, .6):
        if delay:
            time.sleep(delay)
        client = KiCad(socket_path=socket, kicad_token=token, timeout_ms=1800)
        try:
            client.get_version()
        except ApiError as exc:
            if exc.code != ApiStatusCode.AS_TOKEN_MISMATCH:
                raise
            mismatches += 1
            rejected.append(client)
            continue
        except IPCError as exc:
            if "connection refused" not in str(exc).lower():
                raise
            refused += 1
            continue
        return client, only_board(client)
    raise RuntimeError(
        "Could not reach the KiCad instance that launched ViaFence. "
        f"Token mismatches: {mismatches}. Connection refusals: {refused}. "
        "No changes made. Retry from the target PCB Editor. If this persists, "
        "close the other KiCad instance and retry.")
