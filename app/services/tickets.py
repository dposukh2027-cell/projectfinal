from sqlalchemy.orm import Session

from app.ai.orchestrator import triage
from app.repositories.tickets import TicketRepository
from app.schemas.errors import AppError
from app.schemas.models import TicketCreate, TicketStatus

ALLOWED_TRANSITIONS = {"open": {"in_progress"}, "in_progress": {"resolved"}, "resolved": set()}


class TicketService:
    def __init__(self, session: Session):
        self.session = session
        self.repo = TicketRepository(session)

    async def create(self, user_id: int, data: TicketCreate, idempotency_key: str | None):
        if idempotency_key:
            existing = self.repo.idempotent_ticket(user_id, idempotency_key)
            if existing:
                return existing
        analysis = await triage(data.title, data.description, user_id)
        ticket = self.repo.add_ticket(owner_id=user_id, title=data.title, description=data.description, status="open", category=str(analysis.category), priority=str(analysis.priority), summary=analysis.summary, suggested_reply=analysis.suggested_reply, confidence=analysis.confidence, missing_info=analysis.missing_info, provider_kind=str(analysis.provider_kind))
        self.repo.add_reply_version(ticket.id, analysis.suggested_reply, edited=False)
        if idempotency_key:
            self.repo.add_idempotency(user_id, idempotency_key, ticket.id)
        self.session.commit()
        return self.repo.get(ticket.id)

    def accessible(self, ticket_id: int, user_id: int, role: str):
        ticket = self.repo.get(ticket_id)
        if not ticket:
            raise AppError(404, "not_found", "Ticket not found")
        if role == "client" and ticket.owner_id != user_id:
            raise AppError(403, "forbidden", "You cannot access this ticket")
        return ticket

    def update(self, ticket, actor: str, status: TicketStatus | None, suggested_reply: str | None, approve: bool = False):
        if status == TicketStatus.resolved:
            latest_reply = next((version for version in reversed(ticket.reply_versions) if version.body == ticket.suggested_reply), None)
            if not latest_reply or not latest_reply.approved:
                raise AppError(400, "reply_required", "Publish an agent reply before resolving this ticket")
        if status and status.value != ticket.status:
            if status.value not in ALLOWED_TRANSITIONS[ticket.status]:
                raise AppError(400, "invalid_transition", "Ticket status transition is not allowed")
            self.repo.add_audit(ticket.id, actor, ticket.status, status.value)
            ticket.status = status.value
        if suggested_reply is not None:
            edited = suggested_reply != ticket.suggested_reply
            ticket.suggested_reply = suggested_reply
            self.repo.add_reply_version(ticket.id, suggested_reply, edited=edited, approved=approve)
        elif approve:
            latest_reply = next((version for version in reversed(ticket.reply_versions) if version.body == ticket.suggested_reply), None)
            self.repo.add_reply_version(ticket.id, ticket.suggested_reply, edited=latest_reply.edited if latest_reply else False, approved=True)
        self.session.commit()
        return self.repo.get(ticket.id)
