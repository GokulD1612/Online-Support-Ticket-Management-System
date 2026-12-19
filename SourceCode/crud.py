from datetime import datetime

from sqlalchemy.orm import Session, joinedload

from .models import SupportTicket
from .schemas import TicketCreate


class TicketStore:
    def __init__(self, db: Session):
        self.db = db

    def create(self, data: TicketCreate, user_id: int) -> SupportTicket:
        ticket = SupportTicket(**data.model_dump(), user_id=user_id)
        self.db.add(ticket)
        self.db.commit()
        self.db.refresh(ticket)
        return ticket

    def list_for_user(self, user_id: int) -> list[SupportTicket]:
        return self.db.query(SupportTicket).filter(SupportTicket.user_id == user_id).order_by(SupportTicket.created_at.desc()).all()

    def list_all(self) -> list[SupportTicket]:
        return self.db.query(SupportTicket).options(joinedload(SupportTicket.owner)).order_by(SupportTicket.created_at.desc()).all()

    def get_by_id(self, ticket_id: int) -> SupportTicket | None:
        return self.db.query(SupportTicket).options(joinedload(SupportTicket.owner)).filter(SupportTicket.id == ticket_id).first()

    def update(self, ticket: SupportTicket, changes: dict) -> SupportTicket:
        for field, value in changes.items():
            setattr(ticket, field, value)
        ticket.updated_at = datetime.utcnow()
        self.db.commit()
        self.db.refresh(ticket)
        return ticket

    def delete(self, ticket: SupportTicket) -> None:
        self.db.delete(ticket)
        self.db.commit()