"""
Shared gRPC channel and stub factory for the HTTP gateway.

Both the gRPC server and the HTTP gateway run in the same process on the same
event loop. The channel connects to localhost:50051 over insecure plaintext
(internal only — never exposed outside the container/host).

init_channel() is called once in the FastAPI lifespan after the gRPC server
starts. close_channel() is called on shutdown.
"""

import grpc.aio

from app.grpc_generated import library_pb2_grpc

_GRPC_ADDR = "localhost:50051"
_channel: grpc.aio.Channel | None = None


def init_channel() -> None:
    """Open the insecure channel to the in-process gRPC server."""
    global _channel
    _channel = grpc.aio.insecure_channel(_GRPC_ADDR)


async def close_channel() -> None:
    """Gracefully close the channel on application shutdown."""
    global _channel
    if _channel is not None:
        await _channel.close()
        _channel = None


def _ch() -> grpc.aio.Channel:
    """Return the module-level channel (must call init_channel first)."""
    if _channel is None:
        raise RuntimeError("gRPC channel not initialised — ensure init_channel() was called in lifespan")
    return _channel


# ── Stub accessors ─────────────────────────────────────────────────────────────

def auth_stub() -> library_pb2_grpc.AuthServiceStub:
    return library_pb2_grpc.AuthServiceStub(_ch())


def member_stub() -> library_pb2_grpc.MemberServiceStub:
    return library_pb2_grpc.MemberServiceStub(_ch())


def book_stub() -> library_pb2_grpc.BookServiceStub:
    return library_pb2_grpc.BookServiceStub(_ch())


def loan_stub() -> library_pb2_grpc.LoanServiceStub:
    return library_pb2_grpc.LoanServiceStub(_ch())


def policy_stub() -> library_pb2_grpc.PolicyServiceStub:
    return library_pb2_grpc.PolicyServiceStub(_ch())


def admin_stub() -> library_pb2_grpc.AdminServiceStub:
    return library_pb2_grpc.AdminServiceStub(_ch())


def staff_stub() -> library_pb2_grpc.StaffServiceStub:
    return library_pb2_grpc.StaffServiceStub(_ch())


def log_stub() -> library_pb2_grpc.LogServiceStub:
    return library_pb2_grpc.LogServiceStub(_ch())
