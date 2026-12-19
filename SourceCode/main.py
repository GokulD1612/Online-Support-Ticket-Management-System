import logging
import os
import secrets
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import func
from sqlalchemy.orm import Session
from starlette.middleware.sessions import SessionMiddleware

from . import cache
from .database import Base, engine, get_db
from .logging_config import configure_logging
from .models import SupportTicket, User
from .schemas import (
    AdminDashboard,
    AdminTicketOut,
    AdminTicketPatch,
    LoginRequest,
    TicketCreate,
    TicketOut,
    TicketPatch,
    TicketPut,
    UserCreate,
    UserDashboard,
    UserOut,
)
from .auth import hash_password, verify_password
from .crud import TicketStore


logger = configure_logging()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title="Online Support Ticket Management System", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    SessionMiddleware,
    secret_key=os.getenv("SESSION_SECRET") or secrets.token_urlsafe(32),
    same_site="lax",
    https_only=os.getenv("COOKIE_HTTPS_ONLY", "false").lower() == "true",
)


def get_ticket_store(db: Session = Depends(get_db)) -> TicketStore:
    return TicketStore(db)


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    user_id = request.session.get("user_id")
    if not isinstance(user_id, int):
        raise HTTPException(status_code=401, detail="Authentication required")
    user = db.query(User).filter(User.id == user_id).first()
    if user is None or not user.is_active:
        request.session.clear()
        raise HTTPException(status_code=401, detail="Authentication required")
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="You do not have permission to access this resource")
    return user


def require_normal_user(user: User = Depends(get_current_user)) -> User:
    if user.role != "user":
        raise HTTPException(status_code=403, detail="You do not have permission to access this resource")
    return user


def get_owned_ticket(ticket_id: int, user: User, store: TicketStore) -> SupportTicket:
    ticket = store.get_by_id(ticket_id)
    if ticket is None:
        raise HTTPException(status_code=404, detail="Ticket not found")
    if user.role != "admin" and ticket.user_id != user.id:
        raise HTTPException(status_code=404, detail="Ticket not found")
    return ticket


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError):
    logger.warning("Request validation failed for %s %s", request.method, request.url.path)
    return JSONResponse(status_code=422, content={"detail": jsonable_encoder(exc.errors())})


@app.exception_handler(HTTPException)
async def http_error_handler(request: Request, exc: HTTPException):
    if exc.status_code in (401, 403, 404, 409):
        logger.warning("HTTP %s for %s %s", exc.status_code, request.method, request.url.path)
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail}, headers=exc.headers)


@app.exception_handler(Exception)
async def unexpected_error_handler(request: Request, exc: Exception):
    logger.exception("Unexpected application exception for %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "An unexpected error occurred"})


@app.post("/register", response_model=UserOut, status_code=201)
def register(payload: UserCreate, db: Session = Depends(get_db)):
    existing = db.query(User).filter(func.lower(User.email) == payload.email.lower()).first()
    if existing:
        raise HTTPException(status_code=409, detail="Email already registered")
    user = User(name=payload.name.strip(), email=payload.email.lower(), password=hash_password(payload.password), role="user")
    db.add(user)
    db.commit()
    db.refresh(user)
    logger.info("New user registered: user_id=%s", user.id)
    return user


@app.post("/login")
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    user = db.query(User).filter(func.lower(User.email) == payload.email.lower()).first()
    if user is None or not verify_password(payload.password, user.password) or not user.is_active:
        logger.warning("Invalid login credentials")
        raise HTTPException(status_code=401, detail="Invalid email or password")
    request.session.clear()
    request.session["user_id"] = user.id
    request.session["role"] = user.role
    logger.info("User logged in successfully: user_id=%s", user.id)
    return {"message": "Login successful", "user_id": user.id, "role": user.role}


@app.post("/logout")
def logout(request: Request):
    request.session.clear()
    logger.info("User logged out")
    return {"message": "Logout successful"}


@app.get("/dashboard", response_model=UserDashboard)
def user_dashboard(user: User = Depends(require_normal_user), db: Session = Depends(get_db)):
    counts = dict(db.query(SupportTicket.status, func.count(SupportTicket.id)).filter(SupportTicket.user_id == user.id).group_by(SupportTicket.status).all())
    recent = db.query(SupportTicket).filter(SupportTicket.user_id == user.id).order_by(SupportTicket.created_at.desc()).limit(5).all()
    total = sum(counts.values())
    return UserDashboard(
        user_id=user.id,
        user_name=user.name,
        welcome_message=f"Welcome {user.name} (User ID: {user.id})",
        total_tickets=total,
        open_tickets=counts.get("Open", 0),
        in_progress_tickets=counts.get("In Progress", 0),
        resolved_tickets=counts.get("Resolved", 0),
        recent_tickets=recent,
    )


@app.post("/tickets", response_model=TicketOut, status_code=201)
def create_ticket(payload: TicketCreate, user: User = Depends(require_normal_user), store: TicketStore = Depends(get_ticket_store)):
    ticket = store.create(payload, user.id)
    cache.invalidate_all_ticket_lists()
    logger.info("Ticket created successfully: ticket_id=%s user_id=%s", ticket.id, user.id)
    return ticket


@app.get("/tickets", response_model=list[TicketOut])
def list_tickets(user: User = Depends(get_current_user), store: TicketStore = Depends(get_ticket_store)):
    cached = cache.get_ticket_list(user.id)
    if cached is not None:
        if user.role == "admin":
            logger.info("Administrator retrieved tickets from cache: admin_id=%s count=%s", user.id, len(cached))
        else:
            logger.info("Tickets retrieved from cache: user_id=%s", user.id)
        return cached
    tickets = store.list_all() if user.role == "admin" else store.list_for_user(user.id)
    result = [TicketOut.model_validate(ticket).model_dump(mode="json") for ticket in tickets]
    cache.set_ticket_list(user.id, result)
    if user.role == "admin":
        logger.info("Administrator retrieved tickets: admin_id=%s count=%s", user.id, len(tickets))
    else:
        logger.info("Tickets retrieved: user_id=%s count=%s", user.id, len(tickets))
    return result


@app.get("/tickets/{ticket_id}", response_model=TicketOut)
def read_ticket(ticket_id: int, user: User = Depends(get_current_user), store: TicketStore = Depends(get_ticket_store)):
    ticket = get_owned_ticket(ticket_id, user, store)
    if user.role == "admin":
        logger.info("Administrator retrieved ticket: ticket_id=%s admin_id=%s", ticket_id, user.id)
    else:
        logger.info("Ticket retrieved: ticket_id=%s user_id=%s", ticket_id, user.id)
    return ticket


@app.put("/tickets/{ticket_id}", response_model=TicketOut)
def replace_ticket(ticket_id: int, payload: TicketPut, user: User = Depends(get_current_user), store: TicketStore = Depends(get_ticket_store)):
    ticket = get_owned_ticket(ticket_id, user, store)
    updated = store.update(ticket, payload.model_dump())
    cache.invalidate_all_ticket_lists()
    logger.info("Ticket updated successfully: ticket_id=%s user_id=%s", ticket_id, user.id)
    return updated


@app.patch("/tickets/{ticket_id}", response_model=TicketOut)
def patch_ticket(ticket_id: int, payload: TicketPatch, user: User = Depends(get_current_user), store: TicketStore = Depends(get_ticket_store)):
    ticket = get_owned_ticket(ticket_id, user, store)
    updated = store.update(ticket, payload.model_dump(exclude_unset=True))
    cache.invalidate_all_ticket_lists()
    logger.info("Ticket updated successfully: ticket_id=%s user_id=%s", ticket_id, user.id)
    return updated


@app.delete("/tickets/{ticket_id}")
def delete_ticket(ticket_id: int, user: User = Depends(get_current_user), store: TicketStore = Depends(get_ticket_store)):
    ticket = get_owned_ticket(ticket_id, user, store)
    owner_id = ticket.user_id
    store.delete(ticket)
    cache.invalidate_all_ticket_lists()
    logger.info("Ticket deleted: ticket_id=%s user_id=%s", ticket_id, user.id)
    return {"message": "Ticket deleted successfully"}


@app.get("/admin/dashboard", response_model=AdminDashboard)
def admin_dashboard(db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    counts = dict(db.query(SupportTicket.status, func.count(SupportTicket.id)).group_by(SupportTicket.status).all())
    dashboard = AdminDashboard(
        total_users=db.query(User).count(),
        total_tickets=sum(counts.values()),
        open_tickets=counts.get("Open", 0),
        in_progress_tickets=counts.get("In Progress", 0),
        resolved_tickets=counts.get("Resolved", 0),
        closed_tickets=counts.get("Closed", 0),
    )
    logger.info("Administrator accessed dashboard: admin_id=%s", admin.id)
    return dashboard


@app.get("/admin/users", response_model=list[UserOut])
def admin_users(db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    users = db.query(User).order_by(User.id).all()
    logger.info("Administrator retrieved users: admin_id=%s count=%s", admin.id, len(users))
    return users


@app.get("/admin/tickets", response_model=list[AdminTicketOut])
def admin_tickets(store: TicketStore = Depends(get_ticket_store), admin: User = Depends(require_admin)):
    tickets = store.list_all()
    logger.info("Administrator retrieved all tickets: admin_id=%s count=%s", admin.id, len(tickets))
    return tickets


@app.patch("/admin/tickets/{ticket_id}", response_model=TicketOut)
def admin_update_ticket(ticket_id: int, payload: AdminTicketPatch, store: TicketStore = Depends(get_ticket_store), admin: User = Depends(require_admin)):
    ticket = store.get_by_id(ticket_id)
    if ticket is None:
        raise HTTPException(status_code=404, detail="Ticket not found")
    updated = store.update(ticket, payload.model_dump(exclude_unset=True))
    cache.invalidate_all_ticket_lists()
    logger.info("Administrator updated ticket: ticket_id=%s admin_id=%s", ticket_id, admin.id)
    return updated