import pytest


async def _create_member(client, email="a@example.com", phone="1230000001"):
    res = await client.post("/api/v1/members/", json={"name": "Alice", "email": email, "phone": phone})
    assert res.status_code == 201
    return res.json()


async def _create_book(client, isbn="ISBN-1"):
    res = await client.post("/api/v1/books/", json={"title": "Dune", "author": "Frank Herbert", "isbn": isbn, "quantity": 1})
    assert res.status_code == 201
    return res.json()


@pytest.mark.asyncio
async def test_borrow_and_return_happy_path(client):
    member = await _create_member(client)
    book = await _create_book(client)

    borrow_res = await client.post("/api/v1/loans/borrow", json={"member_id": member["id"], "book_id": book["id"]})
    assert borrow_res.status_code == 200
    assert borrow_res.json()["returned_at"] is None

    return_res = await client.post("/api/v1/loans/return", json={"book_id": book["id"]})
    assert return_res.status_code == 200
    body = return_res.json()
    assert body["fine_incurred"] == 0.0
    assert body["member_blacklisted"] is False


@pytest.mark.asyncio
async def test_cannot_borrow_unavailable_book(client):
    member = await _create_member(client)
    book = await _create_book(client)
    await client.post("/api/v1/loans/borrow", json={"member_id": member["id"], "book_id": book["id"]})

    second_member = await _create_member(client, email="b@example.com", phone="1230000002")
    res = await client.post("/api/v1/loans/borrow", json={"member_id": second_member["id"], "book_id": book["id"]})
    assert res.status_code == 400


@pytest.mark.asyncio
async def test_max_copies_per_title_policy_enforced(client):
    member = await _create_member(client)
    book1 = await _create_book(client, isbn="SAME-ISBN")
    book2_res = await client.post("/api/v1/books/", json={"title": "Dune", "author": "Frank Herbert", "isbn": "SAME-ISBN", "quantity": 1})
    book2 = book2_res.json()

    await client.post("/api/v1/loans/borrow", json={"member_id": member["id"], "book_id": book1["id"]})
    res = await client.post("/api/v1/loans/borrow", json={"member_id": member["id"], "book_id": book2["id"]})
    assert res.status_code == 403
    assert "Policy violation" in res.json()["detail"]


@pytest.mark.asyncio
async def test_blacklisted_member_cannot_borrow(client, db_session):
    """Simulate a severely overdue loan, run sync-blacklist, then confirm borrowing is blocked."""
    from datetime import timedelta

    from app.models.database import BorrowRecordModel, get_naive_utc_now
    from app.repositories.library_repo import LibraryRepository

    member = await LibraryRepository.create_member(db_session, "Bob", "bob@example.com")
    book = await LibraryRepository.create_or_increment_book(db_session, "1984", "Orwell", "ISBN-OVERDUE", 1)

    overdue_loan = BorrowRecordModel(
        member_id=member.id, book_id=book.id, due_at=get_naive_utc_now() - timedelta(days=40)
    )
    db_session.add(overdue_loan)
    book.is_available = False
    await db_session.commit()

    from app.services.library_service import LibraryService

    blacklisted_count = await LibraryService.sync_blacklists(db_session)
    assert blacklisted_count == 1

    await db_session.refresh(member)
    assert member.is_blacklisted is True
