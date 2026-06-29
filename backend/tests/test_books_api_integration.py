"""
Integration test for the exact bug reported: GET /api/v1/books/ was returning
500 because LibraryRepository.list_books() didn't exist. This guards the fix.
"""
import pytest


@pytest.mark.asyncio
async def test_get_books_empty_catalog_returns_200(client):
    res = await client.get("/api/v1/books/")
    assert res.status_code == 200
    assert res.json() == []


@pytest.mark.asyncio
async def test_create_then_list_books(client):
    create_res = await client.post(
        "/api/v1/books/",
        json={"title": "Dune", "author": "Frank Herbert", "isbn": "9780441013593", "quantity": 3},
    )
    assert create_res.status_code == 201

    list_res = await client.get("/api/v1/books/")
    assert list_res.status_code == 200
    books = list_res.json()
    assert len(books) == 3
    assert all(b["title"] == "Dune" for b in books)


@pytest.mark.asyncio
async def test_grouped_inventory_reflects_availability(client):
    await client.post(
        "/api/v1/books/", json={"title": "Dune", "author": "Frank Herbert", "isbn": "ISBN-1", "quantity": 2}
    )
    res = await client.get("/api/v1/books/inventory/grouped")
    assert res.status_code == 200
    rows = res.json()
    assert len(rows) == 1
    assert rows[0]["total_copies"] == 2
    assert rows[0]["available_copies"] == 2


@pytest.mark.asyncio
async def test_isbn_lookup_normalizes_case(client):
    await client.post(
        "/api/v1/books/", json={"title": "Dune", "author": "Frank Herbert", "isbn": "isbn-lower", "quantity": 1}
    )
    res = await client.get("/api/v1/books/by-isbn/ISBN-LOWER")
    assert res.status_code == 200
    assert res.json()["title"] == "Dune"
