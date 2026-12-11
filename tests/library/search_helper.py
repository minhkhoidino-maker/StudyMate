"""v2 (D25): `GET /search` of the Library page is gone; the search under the chat and exams stays.
The Library tests call it directly as the student would be searched for."""

from src.db import SessionLocal
from src.models.tables import UserRow
from src.retrieval.search import search


def search_as(email: str, query: str, **filters) -> list[dict]:
    """The search hits of `query` for the account with this email, as the API used to return."""
    with SessionLocal() as db:
        user = db.query(UserRow).filter_by(email=email).one()
        return [hit.model_dump(mode="json") for hit in search(db, user.id, query, **filters)]
