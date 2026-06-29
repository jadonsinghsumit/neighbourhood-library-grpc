import logging
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api import schemas
from app.core.security import get_current_user, require_admin
from app.models.database import get_db
from app.repositories.library_repo import LibraryRepository

router = APIRouter(prefix="/api/v1/books", tags=["books"])
logger = logging.getLogger("library_audit")


@router.get("/", response_model=List[schemas.Book])
async def read_books(db: AsyncSession = Depends(get_db), user=Depends(get_current_user)):
    logger.debug(f"[Books] List all books — requested by '{user.username}'")
    books = await LibraryRepository.list_books(db)
    logger.debug(f"[Books] Returned {len(books)} book record(s)")
    return books


@router.get("/by-isbn/{isbn}", response_model=Optional[schemas.Book])
async def read_book_by_isbn(isbn: str, db: AsyncSession = Depends(get_db), user=Depends(get_current_user)):
    logger.debug(f"[Books] ISBN lookup: '{isbn}' by '{user.username}'")
    book = await LibraryRepository.get_book_by_isbn(db, isbn)
    if book:
        logger.debug(f"[Books] ISBN '{isbn}' found → '{book.title}' by {book.author}")
    else:
        logger.debug(f"[Books] ISBN '{isbn}' not in catalog — new entry")
    return book


@router.get("/inventory/grouped", response_model=List[schemas.GroupedInventory])
async def read_grouped_inventory(db: AsyncSession = Depends(get_db), user=Depends(get_current_user)):
    logger.debug(f"[Books] Grouped inventory requested by '{user.username}'")
    inv = await LibraryRepository.get_grouped_inventory(db)
    logger.debug(f"[Books] Grouped inventory: {len(inv)} distinct title(s)")
    return inv


@router.post("/", response_model=schemas.Book, status_code=status.HTTP_201_CREATED)
async def create_book(book: schemas.BookCreate, db: AsyncSession = Depends(get_db), user=Depends(get_current_user)):
    logger.info(
        f"[Books] ADD BOOK — title='{book.title}' author='{book.author}' "
        f"isbn='{book.isbn}' qty={book.quantity or 1} | by '{user.username}'"
    )
    result = await LibraryRepository.create_or_increment_book(
        db, book.title, book.author, book.isbn, book.quantity or 1
    )
    logger.info(f"[Books] Book record id={result.id} updated — isbn='{book.isbn}' available={result.is_available}")
    return result


@router.put("/by-isbn/{isbn}", response_model=schemas.BookUpdateResult)
async def admin_update_book(
    isbn: str,
    payload: schemas.BookAdminUpdate,
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    """Admin: edit title/author/isbn and/or total quantity for all copies sharing an ISBN."""
    normalized = isbn.strip().upper()
    loaned = await LibraryRepository.count_loaned_copies_by_isbn(db, normalized)

    # Quantity guard — can never go below the number currently on loan
    if payload.new_total_quantity is not None and payload.new_total_quantity < loaned:
        raise HTTPException(
            status_code=422,
            detail=f"Cannot reduce to {payload.new_total_quantity} — {loaned} cop(ies) currently on loan.",
        )

    # Update metadata
    updated_count = await LibraryRepository.update_books_by_isbn(
        db, normalized, payload.title, payload.author, payload.new_isbn
    )
    if updated_count == 0:
        raise HTTPException(status_code=404, detail=f"No books found with ISBN '{isbn}'")

    effective_isbn = payload.new_isbn.strip().upper() if payload.new_isbn else normalized

    # Adjust quantity
    if payload.new_total_quantity is not None:
        counts = await LibraryRepository.adjust_quantity_by_isbn(db, effective_isbn, payload.new_total_quantity, loaned)
    else:
        inv = await LibraryRepository.get_grouped_inventory(db)
        row = next((r for r in inv if r["isbn"] == effective_isbn), None)
        counts = {"total_copies": row["total_copies"], "available_copies": row["available_copies"]} if row else {"total_copies": updated_count, "available_copies": updated_count - loaned}

    # Fetch final title/author
    sample = await LibraryRepository.get_book_by_isbn(db, effective_isbn)
    logger.info(
        f"[Books] ADMIN UPDATE — isbn='{normalized}'→'{effective_isbn}' "
        f"title='{sample.title if sample else '?'}' total={counts['total_copies']} loaned={loaned} | by '{admin.username}'"
    )
    return schemas.BookUpdateResult(
        isbn=effective_isbn,
        title=sample.title if sample else (payload.title or ""),
        author=sample.author if sample else (payload.author or ""),
        total_copies=counts["total_copies"],
        available_copies=counts["available_copies"],
        loaned_copies=loaned,
    )


@router.delete("/by-isbn/{isbn}", status_code=status.HTTP_204_NO_CONTENT)
async def admin_delete_book(
    isbn: str,
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    """Admin: delete all copies of a book — only allowed when zero copies are on loan."""
    deleted = await LibraryRepository.delete_books_by_isbn(db, isbn)
    if not deleted:
        loaned = await LibraryRepository.count_loaned_copies_by_isbn(db, isbn)
        raise HTTPException(
            status_code=409,
            detail=f"Cannot delete — {loaned} cop(ies) of this book are currently on loan.",
        )
    logger.warning(f"[Books] ADMIN DELETE — isbn='{isbn.strip().upper()}' all copies removed | by '{admin.username}'")
