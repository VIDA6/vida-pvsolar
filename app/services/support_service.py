"""Vida-native support/ticket service."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from ..platform.crm import Ticket
from ..platform.support import SupportMessage, SupportSLAStatus
from . import support_storage


def save_ticket(
    db_path: str | Path,
    ticket: Ticket,
    *,
    actor_id: str,
) -> Ticket:
    return support_storage.put_ticket(
        db_path, ticket, actor_id=actor_id
    )


def assign_ticket(
    db_path: str | Path,
    ticket_id: str,
    owner_id: str,
    *,
    actor_id: str,
    now: datetime | None = None,
) -> Ticket:
    ticket = support_storage.get_ticket(db_path, ticket_id)
    if ticket is None:
        raise ValueError("SUPPORT_TICKET_NOT_FOUND")
    updated = ticket.model_copy(
        update={
            "assigned_to": owner_id,
            "updated_at": now or datetime.now(timezone.utc),
        }
    )
    return support_storage.put_ticket(
        db_path, updated, actor_id=actor_id, action="ASSIGN"
    )


def set_status(
    db_path: str | Path,
    ticket_id: str,
    status: str,
    *,
    actor_id: str,
    now: datetime | None = None,
) -> Ticket:
    ticket = support_storage.get_ticket(db_path, ticket_id)
    if ticket is None:
        raise ValueError("SUPPORT_TICKET_NOT_FOUND")
    updated = Ticket.model_validate(
        {
            **ticket.model_dump(mode="python"),
            "status": status,
            "updated_at": now or datetime.now(timezone.utc),
        }
    )
    return support_storage.put_ticket(
        db_path, updated, actor_id=actor_id, action="STATUS_CHANGE"
    )


def add_message(
    db_path: str | Path,
    message: SupportMessage,
    *,
    actor_id: str,
) -> tuple[SupportMessage, bool]:
    return support_storage.add_message(
        db_path, message, actor_id=actor_id
    )


def evaluate_sla(
    ticket: Ticket,
    messages: list[SupportMessage],
    *,
    now: datetime,
) -> SupportSLAStatus:
    outbound = sorted(
        (
            message.created_at
            for message in messages
            if message.direction == "OUTBOUND"
        )
    )
    first_response_at = outbound[0] if outbound else None

    if ticket.sla_first_response_due_at is None:
        first_state = "NOT_CHECKED"
    elif first_response_at is not None:
        first_state = (
            "MET"
            if first_response_at <= ticket.sla_first_response_due_at
            else "BREACHED"
        )
    else:
        first_state = (
            "PENDING"
            if now <= ticket.sla_first_response_due_at
            else "BREACHED"
        )

    resolved_at = (
        ticket.updated_at
        if ticket.status in {"RESOLVED", "CLOSED"}
        else None
    )
    if ticket.sla_resolution_due_at is None:
        resolution_state = "NOT_CHECKED"
    elif resolved_at is not None:
        resolution_state = (
            "MET"
            if resolved_at <= ticket.sla_resolution_due_at
            else "BREACHED"
        )
    else:
        resolution_state = (
            "PENDING"
            if now <= ticket.sla_resolution_due_at
            else "BREACHED"
        )

    return SupportSLAStatus(
        ticket_id=ticket.ticket_id,
        evaluated_at=now,
        first_response_state=first_state,
        resolution_state=resolution_state,
        first_response_at=first_response_at,
        resolved_at=resolved_at,
    )
