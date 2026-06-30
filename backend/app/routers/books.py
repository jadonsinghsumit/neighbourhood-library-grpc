from typing import List, Optional

import grpc
from fastapi import APIRouter, Depends, status

from app.api import schemas
from app.core.security import get_current_user, require_admin
from app.grpc_client import book_stub
from app.grpc_generated import library_pb2
from app.routers._grpc_helpers import _book, auth_meta, grpc_error_to_http

router = APIRouter(prefix="/api/v1/books", tags=["books"])


@router.get("/", response_model=List[schemas.Book])
async def read_books(user=Depends(get_current_user)):
    try:
        resp = await book_stub().ListBooks(library_pb2.Empty(), metadata=auth_meta(user))
        return [schemas.Book(**_book(b)) for b in resp.books]
    except grpc.RpcError as exc:
        raise grpc_error_to_http(exc)


@router.get("/by-isbn/{isbn}", response_model=Optional[schemas.Book])
async def read_book_by_isbn(isbn: str, user=Depends(get_current_user)):
    try:
        resp = await book_stub().GetBookByIsbn(
            library_pb2.IsbnRequest(isbn=isbn), metadata=auth_meta(user)
        )
        return schemas.Book(**_book(resp.book)) if resp.found else None
    except grpc.RpcError as exc:
        raise grpc_error_to_http(exc)


@router.get("/inventory/grouped", response_model=List[schemas.GroupedInventory])
async def read_grouped_inventory(user=Depends(get_current_user)):
    try:
        resp = await book_stub().GetGroupedInventory(library_pb2.Empty(), metadata=auth_meta(user))
        return [
            schemas.GroupedInventory(
                title=item.title,
                author=item.author,
                isbn=item.isbn,
                total_copies=item.total_copies,
                available_copies=item.available_copies,
            )
            for item in resp.items
        ]
    except grpc.RpcError as exc:
        raise grpc_error_to_http(exc)


@router.post("/", response_model=schemas.Book, status_code=status.HTTP_201_CREATED)
async def create_book(book: schemas.BookCreate, user=Depends(get_current_user)):
    try:
        resp = await book_stub().AddBooks(
            library_pb2.AddBooksRequest(
                title=book.title,
                author=book.author,
                isbn=book.isbn,
                quantity=book.quantity or 1,
            ),
            metadata=auth_meta(user),
        )
        return schemas.Book(**_book(resp))
    except grpc.RpcError as exc:
        raise grpc_error_to_http(exc)


@router.put("/by-isbn/{isbn}", response_model=schemas.BookUpdateResult)
async def admin_update_book(isbn: str, payload: schemas.BookAdminUpdate, admin=Depends(require_admin)):
    try:
        resp = await book_stub().UpdateBookByIsbn(
            library_pb2.UpdateBookByIsbnRequest(
                isbn=isbn,
                title=payload.title or "",
                author=payload.author or "",
                new_isbn=payload.new_isbn or "",
                new_total_quantity=payload.new_total_quantity or 0,
                has_quantity=payload.new_total_quantity is not None,
            ),
            metadata=auth_meta(admin),
        )
        return schemas.BookUpdateResult(
            isbn=resp.isbn,
            title=resp.title,
            author=resp.author,
            total_copies=resp.total_copies,
            available_copies=resp.available_copies,
            loaned_copies=resp.loaned_copies,
        )
    except grpc.RpcError as exc:
        raise grpc_error_to_http(exc)


@router.delete("/by-isbn/{isbn}", status_code=status.HTTP_204_NO_CONTENT)
async def admin_delete_book(isbn: str, admin=Depends(require_admin)):
    try:
        await book_stub().DeleteBookByIsbn(
            library_pb2.IsbnRequest(isbn=isbn), metadata=auth_meta(admin)
        )
    except grpc.RpcError as exc:
        raise grpc_error_to_http(exc)
