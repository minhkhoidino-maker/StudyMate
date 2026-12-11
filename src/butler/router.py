"""Butler API routes (v2 WP16, A20). Owner: Khôi. Contract: docs/api.md "Butler"."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from src.auth.deps import current_user, writable_user
from src.butler import service
from src.core import ratelimit
from src.core.config import get_settings
from src.db import get_db
from src.models.schemas import ButlerAction, ButlerMessage, ButlerReply, ButlerSuggestion
from src.models.tables import UserRow

router = APIRouter(tags=["butler"])


@router.post("/butler", response_model=ButlerReply)
def butler_message(
    body: ButlerMessage, user: UserRow = Depends(writable_user), db: Session = Depends(get_db)
) -> ButlerReply:
    """One line in the global chat box: a plan to confirm in own words, or an answer (A20)."""
    ratelimit.check(f"chat:{user.id}", get_settings().CHAT_PER_MINUTE, 60)
    return service.message(db, user, body)


@router.post("/butler/plans/{plan_id}/step", response_model=ButlerReply)
def butler_step(
    plan_id: str, user: UserRow = Depends(writable_user), db: Session = Depends(get_db)
) -> ButlerReply:
    """Run the next confirmed action; call again until `kind` is done (live editing, A20)."""
    return service.step(db, user, plan_id)


@router.post("/butler/plans/{plan_id}/stop", response_model=ButlerReply)
def butler_stop(
    plan_id: str, user: UserRow = Depends(writable_user), db: Session = Depends(get_db)
) -> ButlerReply:
    """Stop before the next action (A20)."""
    return service.stop(db, user, plan_id)


@router.post("/butler/plans/{plan_id}/undo", response_model=ButlerReply)
def butler_undo(
    plan_id: str, user: UserRow = Depends(writable_user), db: Session = Depends(get_db)
) -> ButlerReply:
    """Undo what the plan did, last action first, while its chat exists (A20)."""
    return service.undo(db, user, plan_id)


@router.get("/butler/actions", response_model=list[ButlerAction])
def butler_history(
    conversation_id: int | None = None,
    user: UserRow = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[ButlerAction]:
    """The visible action history, newest first (A20)."""
    return service.history(db, user, conversation_id)


@router.get("/butler/suggestions", response_model=list[ButlerSuggestion])
def butler_suggestions(
    user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> list[ButlerSuggestion]:
    """Small nudges at the right moment: missions left, a deadline at risk, a weak topic before an
    exam, a scheduled Book not opened for a week (Chat module)."""
    return service.suggestions(db, user)
