from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy.orm import Session

from app.api.deps import current_user, get_db, require_role
from app.repositories.models import User
from app.repositories.tickets import TicketRepository
from app.schemas.errors import AppError
from app.schemas.models import CommentCreate, StatsOut, TicketCreate, TicketOut, TicketStatus, TicketUpdate
from app.services.tickets import TicketService

router = APIRouter(tags=["tickets"])


def as_output(ticket, include_agent_data: bool = False) -> TicketOut:
    approved_replies = [item for item in ticket.reply_versions if item.approved]
    visible_replies = ticket.reply_versions if include_agent_data else approved_replies
    suggested_reply = ticket.suggested_reply if include_agent_data else (
        approved_replies[-1].body if approved_replies else "Відповідь агента з’явиться тут після перевірки."
    )
    return TicketOut(
        id=ticket.id, owner_id=ticket.owner_id, title=ticket.title, description=ticket.description, status=ticket.status,
        triage={"category": ticket.category, "priority": ticket.priority, "summary": ticket.summary, "suggested_reply": suggested_reply, "confidence": ticket.confidence, "missing_info": ticket.missing_info, "provider_kind": ticket.provider_kind},
        comments=[{"id": item.id, "author": item.author, "body": item.body, "created_at": item.created_at} for item in ticket.comments],
        reply_versions=[{"id": item.id, "body": item.body, "edited": item.edited, "approved": item.approved, "created_at": item.created_at} for item in visible_replies],
        created_at=ticket.created_at, updated_at=ticket.updated_at,
    )


@router.post("/tickets", response_model=TicketOut, status_code=201)
async def create_ticket(data: TicketCreate, idempotency_key: str | None = Header(default=None, alias="Idempotency-Key", max_length=100), user: User = Depends(require_role("client")), session: Session = Depends(get_db)):
    ticket = await TicketService(session).create(user.id, data, idempotency_key)
    return as_output(ticket)


@router.get("/tickets", response_model=list[TicketOut])
def list_tickets(status: TicketStatus | None = None, priority: str | None = Query(default=None, pattern="^(low|normal|high|critical)$"), category: str | None = Query(default=None, pattern="^(account|billing|bug|feature|security|other)$"), user: User = Depends(current_user), session: Session = Depends(get_db)):
    repo = TicketRepository(session)
    tickets = repo.list(owner_id=user.id if user.role == "client" else None, status=status.value if status else None, priority=priority, category=category)
    return [as_output(ticket, include_agent_data=user.role == "agent") for ticket in tickets]


@router.get("/tickets/{ticket_id}", response_model=TicketOut)
def get_ticket(ticket_id: int, user: User = Depends(current_user), session: Session = Depends(get_db)):
    return as_output(TicketService(session).accessible(ticket_id, user.id, user.role), include_agent_data=user.role == "agent")


@router.post("/tickets/{ticket_id}/comments", response_model=TicketOut)
def add_comment(ticket_id: int, data: CommentCreate, user: User = Depends(require_role("client")), session: Session = Depends(get_db)):
    service = TicketService(session)
    service.accessible(ticket_id, user.id, user.role)
    service.repo.add_comment(ticket_id, user.username, data.body)
    session.commit()
    return as_output(service.repo.get(ticket_id))


@router.patch("/tickets/{ticket_id}", response_model=TicketOut)
def update_ticket(ticket_id: int, data: TicketUpdate, user: User = Depends(require_role("agent")), session: Session = Depends(get_db)):
    service = TicketService(session)
    ticket = service.accessible(ticket_id, user.id, user.role)
    return as_output(service.update(ticket, user.username, data.status, data.suggested_reply), include_agent_data=True)


@router.post("/tickets/{ticket_id}/approve", response_model=TicketOut)
def approve_reply(ticket_id: int, user: User = Depends(require_role("agent")), session: Session = Depends(get_db)):
    service = TicketService(session)
    ticket = service.accessible(ticket_id, user.id, user.role)
    return as_output(service.update(ticket, user.username, None, None, approve=True), include_agent_data=True)


@router.get("/stats", response_model=StatsOut)
def stats(user: User = Depends(require_role("agent")), session: Session = Depends(get_db)):
    return TicketRepository(session).stats()
