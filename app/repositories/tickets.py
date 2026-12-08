from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.repositories.models import Comment, IdempotencyRecord, ReplyVersion, StatusAudit, Ticket


class TicketRepository:
    def __init__(self, session: Session):
        self.session = session

    def idempotent_ticket(self, user_id: int, key: str) -> Ticket | None:
        record = self.session.scalar(select(IdempotencyRecord).where(IdempotencyRecord.user_id == user_id, IdempotencyRecord.key == key))
        return self.get(record.ticket_id) if record else None

    def add_ticket(self, **values) -> Ticket:
        ticket = Ticket(**values)
        self.session.add(ticket)
        self.session.flush()
        return ticket

    def add_idempotency(self, user_id: int, key: str, ticket_id: int) -> None:
        self.session.add(IdempotencyRecord(user_id=user_id, key=key, ticket_id=ticket_id))

    def get(self, ticket_id: int) -> Ticket | None:
        query = select(Ticket).options(joinedload(Ticket.comments), joinedload(Ticket.reply_versions)).where(Ticket.id == ticket_id).execution_options(populate_existing=True)
        return self.session.execute(query).unique().scalar_one_or_none()

    def list(self, owner_id: int | None = None, status: str | None = None, priority: str | None = None, category: str | None = None) -> list[Ticket]:
        query = select(Ticket).options(joinedload(Ticket.comments), joinedload(Ticket.reply_versions))
        if owner_id is not None:
            query = query.where(Ticket.owner_id == owner_id)
        if status:
            query = query.where(Ticket.status == status)
        if priority:
            query = query.where(Ticket.priority == priority)
        if category:
            query = query.where(Ticket.category == category)
        return list(self.session.scalars(query.order_by(Ticket.created_at.desc())).unique())

    def add_comment(self, ticket_id: int, author: str, body: str) -> None:
        self.session.add(Comment(ticket_id=ticket_id, author=author, body=body))

    def add_reply_version(self, ticket_id: int, body: str, edited: bool, approved: bool = False) -> None:
        self.session.add(ReplyVersion(ticket_id=ticket_id, body=body, edited=edited, approved=approved))

    def add_audit(self, ticket_id: int, actor: str, old_status: str, new_status: str) -> None:
        self.session.add(StatusAudit(ticket_id=ticket_id, actor=actor, old_status=old_status, new_status=new_status))

    def stats(self) -> dict:
        statuses = dict(self.session.execute(select(Ticket.status, func.count()).group_by(Ticket.status)).all())
        categories = dict(self.session.execute(select(Ticket.category, func.count()).group_by(Ticket.category)).all())
        critical = self.session.scalar(select(func.count()).select_from(Ticket).where(Ticket.priority == "critical")) or 0
        return {"statuses": statuses, "categories": categories, "critical_priority": critical}
