"""FastAPI backend for the OCTIVIA ordering agent."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from .config import AGENT_NAME, RESTAURANT_NAME, get_settings
from .service import OrderService, SessionEnded, SessionNotFound


# ---------------------------------------------------------------------- schemas
class StartSessionRequest(BaseModel):
    message: str | None = Field(default=None, description="Optional first order, e.g. '2 margherita pizzas'")


class MessageRequest(BaseModel):
    message: str = Field(min_length=1, max_length=1000, description="User text, or an option id such as 'accept_partial'")


class Option(BaseModel):
    id: str
    label: str


class OrderView(BaseModel):
    dish_name: str | None = None
    required_qty: int | None = None
    available_qty: int | None = None
    unit_price: float | None = None
    total_price: float | None = None
    menu_item_id: str | None = None


class MenuCard(BaseModel):
    id: str
    name: str
    category: str
    price: float
    veg: bool
    available_qty: int


class QuantityPrompt(BaseModel):
    menu_item_id: str
    dish_name: str
    max_qty: int = Field(description="Cap for the quantity picker: what's in stock right now")
    unit_price: float


class TurnResponse(BaseModel):
    session_id: str
    reply: str = Field(description="Everything the agent said this turn, joined")
    replies: list[str] = Field(description="Each agent message of this turn separately")
    status: str | None
    awaiting_input: str | None = Field(description="'order', 'decision', or null when the session is over")
    options: list[Option]
    order: OrderView | None
    menu_items: list[MenuCard] = Field(
        default_factory=list,
        description="Dishes to show as tappable cards. Tapping one sends 'select_dish:<id>'.",
    )
    quantity_prompt: QuantityPrompt | None = Field(
        default=None, description="Show a quantity picker (1..max_qty); send the chosen number as the message."
    )
    session_ended: bool
    redirect_to_home: bool = Field(description="True when a retry limit ended the session: send the user to the first page")


class ChatMessage(BaseModel):
    role: str
    content: str


class SessionView(BaseModel):
    session_id: str
    created_at: str
    status: str | None
    awaiting_input: str | None
    options: list[Option]
    order: OrderView | None
    session_ended: bool
    redirect_to_home: bool
    messages: list[ChatMessage]


# ---------------------------------------------------------------------- app
def create_app(service: OrderService | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.service = service or OrderService()
        yield

    app = FastAPI(
        title=f"{RESTAURANT_NAME} – {AGENT_NAME} ordering API",
        description="LangGraph-powered restaurant order agent: order → confirm → cook → serve.",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=get_settings().cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    def svc(request: Request) -> OrderService:
        return request.app.state.service

    @app.get("/", tags=["meta"])
    def root():
        return {"restaurant": RESTAURANT_NAME, "agent": AGENT_NAME, "docs": "/docs"}

    @app.get("/health", tags=["meta"])
    def health():
        return {"status": "ok"}

    @app.get("/menu", tags=["menu"])
    def get_menu(request: Request):
        return svc(request).menu.to_dict()

    @app.get("/menu/{item_id}", tags=["menu"])
    def get_menu_item(item_id: str, request: Request):
        item = svc(request).menu.get(item_id)
        if not item:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"Menu item {item_id} not found")
        return item.to_dict()

    @app.post("/sessions", response_model=TurnResponse, status_code=status.HTTP_201_CREATED, tags=["sessions"])
    def start_session(request: Request, body: StartSessionRequest | None = None):
        msg = body.message if body else None
        return svc(request).start_session(msg)

    @app.get("/sessions", tags=["sessions"])
    def list_sessions(request: Request):
        return svc(request).list_sessions()

    @app.post("/sessions/{session_id}/messages", response_model=TurnResponse, tags=["sessions"])
    def send_message(session_id: str, body: MessageRequest, request: Request):
        try:
            return svc(request).send_message(session_id, body.message)
        except SessionNotFound:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Session not found") from None
        except SessionEnded:
            raise HTTPException(status.HTTP_409_CONFLICT, "Session has ended; start a new session") from None

    @app.get("/sessions/{session_id}", response_model=SessionView, tags=["sessions"])
    def get_session(session_id: str, request: Request):
        try:
            return svc(request).get_session(session_id)
        except SessionNotFound:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Session not found") from None

    @app.get("/sessions/{session_id}/debug", tags=["internal"])
    def debug_session(session_id: str, request: Request):
        """Internal diagnostics (final_message, retry counters, node trail). Not for end users."""
        try:
            return svc(request).debug_session(session_id)
        except SessionNotFound:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Session not found") from None

    @app.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["sessions"])
    def delete_session(session_id: str, request: Request):
        try:
            svc(request).delete_session(session_id)
        except SessionNotFound:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Session not found") from None

    return app


app = create_app()
