from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.platform.crm import Ticket
from app.platform.support import SupportInbox, SupportMessage, SupportTemplate
from app.services import support_service, support_storage


NOW = datetime(2026, 10, 5, 12, 0, tzinfo=timezone.utc)


def _ticket(**overrides):
    values = {
        "ticket_id": "ticket.1",
        "subject_type": "PROJECT",
        "subject_id": "project.1",
        "status": "OPEN",
        "title": "Engineering information needed",
        "priority": "HIGH",
        "channel": "WEB",
        "created_at": NOW,
    }
    values.update(overrides)
    return Ticket(**values)


def test_ticket_persistence_assignment_status_and_audit(tmp_path):
    db = tmp_path / "support.sqlite3"
    support_service.save_ticket(db, _ticket(), actor_id="user.manager")
    assigned = support_service.assign_ticket(
        db,
        "ticket.1",
        "user.engineer",
        actor_id="user.manager",
        now=NOW + timedelta(minutes=5),
    )
    assert assigned.assigned_to == "user.engineer"

    resolved = support_service.set_status(
        db,
        "ticket.1",
        "RESOLVED",
        actor_id="user.engineer",
        now=NOW + timedelta(hours=1),
    )
    assert resolved.status == "RESOLVED"
    assert resolved.updated_at == NOW + timedelta(hours=1)

    events = support_storage.list_audit_events(db, "ticket.1")
    assert [event.action for event in events] == [
        "CREATE", "ASSIGN", "STATUS_CHANGE"
    ]


def test_message_storage_is_idempotent_and_conflict_safe(tmp_path):
    db = tmp_path / "support.sqlite3"
    support_service.save_ticket(db, _ticket(), actor_id="user.manager")
    message = SupportMessage(
        message_id="message.1",
        ticket_id="ticket.1",
        direction="INBOUND",
        channel="WEB",
        sender_id="customer.1",
        body="Please review the bill.",
        created_at=NOW + timedelta(minutes=1),
    )
    first, replay1 = support_service.add_message(
        db, message, actor_id="customer.1"
    )
    second, replay2 = support_service.add_message(
        db, message, actor_id="customer.1"
    )
    assert first == second == message
    assert replay1 is False
    assert replay2 is True

    changed = message.model_copy(update={"body": "Changed body"})
    with pytest.raises(ValueError, match="SUPPORT_MESSAGE_ID_CONFLICT"):
        support_service.add_message(
            db, changed, actor_id="customer.1"
        )


def test_message_requires_existing_ticket(tmp_path):
    db = tmp_path / "support.sqlite3"
    message = SupportMessage(
        message_id="message.missing",
        ticket_id="ticket.missing",
        direction="INBOUND",
        channel="API",
        sender_id="customer.1",
        body="hello",
        created_at=NOW,
    )
    with pytest.raises(ValueError, match="SUPPORT_TICKET_NOT_FOUND"):
        support_service.add_message(db, message, actor_id="customer.1")


def test_sla_uses_only_explicit_deadlines(tmp_path):
    ticket = _ticket(
        sla_first_response_due_at=NOW + timedelta(minutes=30),
        sla_resolution_due_at=NOW + timedelta(hours=2),
    )
    outbound = SupportMessage(
        message_id="message.out",
        ticket_id=ticket.ticket_id,
        direction="OUTBOUND",
        channel="WEB",
        sender_id="user.engineer",
        body="We are reviewing this.",
        created_at=NOW + timedelta(minutes=20),
    )
    status = support_service.evaluate_sla(
        ticket,
        [outbound],
        now=NOW + timedelta(hours=1),
    )
    assert status.first_response_state == "MET"
    assert status.resolution_state == "PENDING"

    no_policy = support_service.evaluate_sla(
        _ticket(),
        [],
        now=NOW + timedelta(days=30),
    )
    assert no_policy.first_response_state == "NOT_CHECKED"
    assert no_policy.resolution_state == "NOT_CHECKED"


def test_resolution_sla_uses_explicit_status_timestamp():
    ticket = _ticket(
        status="RESOLVED",
        sla_resolution_due_at=NOW + timedelta(hours=2),
        updated_at=NOW + timedelta(hours=1),
    )
    status = support_service.evaluate_sla(
        ticket, [], now=NOW + timedelta(hours=3)
    )
    assert status.resolution_state == "MET"
    assert status.resolved_at == NOW + timedelta(hours=1)


def test_inbox_and_template_storage_do_not_imply_delivery(tmp_path):
    db = tmp_path / "support.sqlite3"
    inbox = SupportInbox(
        inbox_id="inbox.web",
        name="Website Support",
        channels=["WEB", "EMAIL"],
        updated_at=NOW,
    )
    template = SupportTemplate(
        template_id="template.need-info",
        name="Need Information",
        body="Please provide the missing engineering information.",
        updated_at=NOW,
    )
    assert support_storage.put_inbox(db, inbox) == inbox
    assert support_storage.put_template(db, template) == template
    # Storage only: no email/webhook/network-delivery runtime is invoked.


def test_schema_version_is_explicit(tmp_path):
    status = support_storage.initialize_store(tmp_path / "support.sqlite3")
    assert status == {
        "state": "READY",
        "schema_version": "1.0",
        "migration_version": 1,
    }
