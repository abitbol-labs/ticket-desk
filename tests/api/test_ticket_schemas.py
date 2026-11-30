import pytest
from pydantic import ValidationError

from ticket_desk.api.tickets.models import TicketEnvironment, TicketOutcome
from ticket_desk.api.tickets.schemas import (
    TicketApprove,
    TicketCancel,
    TicketClose,
    TicketCreate,
    TicketReject,
)


def test_ticket_create_trims_title_and_actor() -> None:
    payload = TicketCreate(
        title=" Test Title ", environment=TicketEnvironment.LOCAL, actor=" test-actor "
    )

    assert payload.title == "Test Title"
    assert payload.actor == "test-actor"


@pytest.mark.parametrize(
    ("title", "actor"),
    [
        ("", "test-actor"),
        ("test-title", ""),
        ("  ", "test-actor"),
        ("test-title", "\t\n"),
    ],
)
def test_ticket_create_rejects_whitespace_only(
    title: str,
    actor: str,
) -> None:
    with pytest.raises(
        ValidationError, match="String should have at least 1 character"
    ):
        TicketCreate(
            title=title,
            actor=actor,
            environment=TicketEnvironment.LOCAL,
        )


@pytest.mark.parametrize("comment", ["", " ", "   "])
def test_ticket_comment_whitespace_is_none(comment: str) -> None:
    payload = TicketCreate(
        title="Test title",
        actor="test-actor",
        environment=TicketEnvironment.PRODUCTION,
        comment=comment,
    )

    assert payload.comment is None


def test_ticket_comment_is_preserved() -> None:
    payload = TicketCreate(
        title="Test title",
        actor="test-actor",
        environment=TicketEnvironment.STAGING,
        comment="test comment",
    )

    assert payload.comment == "test comment"


def test_ticket_description_and_comment_default_to_none() -> None:
    payload = TicketCreate(
        title="Test title",
        actor="test-actor",
        environment=TicketEnvironment.DEVELOPMENT,
    )

    assert payload.description is None
    assert payload.comment is None


@pytest.mark.parametrize(
    ("title", "actor", "description", "comment"),
    [
        ("x" * 201, "test-actor", "test-description", "test-comment"),
        ("test-title", "x" * 101, "test-description", "test-comment"),
        ("test-title", "test-actor", "x" * 2001, "test-comment"),
        ("test-title", "test-actor", "test-description", "x" * 1001),
    ],
)
def test_ticket_fields_rejects_exceeded_limit(
    title: str,
    actor: str,
    description: str,
    comment: str,
) -> None:
    with pytest.raises(
        ValidationError,
        match="String should have at most",
    ):
        TicketCreate(
            title=title,
            actor=actor,
            environment=TicketEnvironment.LOCAL,
            description=description,
            comment=comment,
        )


def test_ticket_approve_trims_actor() -> None:
    payload = TicketApprove(actor="  reviewer  ")
    assert payload.actor == "reviewer"


@pytest.mark.parametrize("actor", ["", " ", "\t\n"])
def test_ticket_approve_rejects_blank_actor(actor: str) -> None:
    with pytest.raises(ValidationError) as exc_info:
        TicketApprove(actor=actor)
    assert exc_info.value.errors()[0]["loc"] == ("actor",)
    assert exc_info.value.errors()[0]["type"] == "string_too_short"


def test_ticket_approve_requires_actor() -> None:
    with pytest.raises(ValidationError) as exc_info:
        TicketApprove.model_validate({})
    assert exc_info.value.errors()[0]["loc"] == ("actor",)
    assert exc_info.value.errors()[0]["type"] == "missing"


@pytest.mark.parametrize(
    ("actor", "comment", "field"),
    [("x" * 101, None, "actor"), ("reviewer", "x" * 1001, "comment")],
)
def test_ticket_approve_rejects_exceeded_limits(
    actor: str, comment: str | None, field: str
) -> None:
    with pytest.raises(ValidationError) as exc_info:
        TicketApprove(actor=actor, comment=comment)
    assert exc_info.value.errors()[0]["loc"] == (field,)
    assert exc_info.value.errors()[0]["type"] == "string_too_long"


def test_ticket_approve_accepts_length_limits_after_trimming() -> None:
    payload = TicketApprove(actor=" " + "x" * 100 + " ", comment="x" * 1000)
    assert payload.actor == "x" * 100
    assert payload.comment == "x" * 1000


def test_ticket_approve_comment_defaults_to_none() -> None:
    assert TicketApprove(actor="reviewer").comment is None


@pytest.mark.parametrize("comment", [None, "", " ", "\t\n"])
def test_ticket_approve_blank_comment_is_none(comment: str | None) -> None:
    assert TicketApprove(actor="reviewer", comment=comment).comment is None


def test_ticket_approve_preserves_nonblank_comment() -> None:
    comment = "  Ready to deploy.  "
    assert TicketApprove(actor="reviewer", comment=comment).comment == comment


def test_ticket_close_trims_actor() -> None:
    payload = TicketClose(outcome=TicketOutcome.SUCCESS, actor="  reviewer  ")
    assert payload.actor == "reviewer"


@pytest.mark.parametrize("actor", ["", " ", "\t\n"])
def test_ticket_close_rejects_blank_actor(actor: str) -> None:
    with pytest.raises(ValidationError) as exc_info:
        TicketClose(outcome=TicketOutcome.SUCCESS, actor=actor)
    assert exc_info.value.errors()[0]["loc"] == ("actor",)
    assert exc_info.value.errors()[0]["type"] == "string_too_short"


def test_ticket_close_requires_actor() -> None:
    with pytest.raises(ValidationError) as exc_info:
        TicketClose.model_validate({"outcome": "success"})
    assert exc_info.value.errors()[0]["loc"] == ("actor",)
    assert exc_info.value.errors()[0]["type"] == "missing"


@pytest.mark.parametrize(
    ("actor", "comment", "field"),
    [("x" * 101, None, "actor"), ("reviewer", "x" * 1001, "comment")],
)
def test_ticket_close_rejects_exceeded_limits(
    actor: str, comment: str | None, field: str
) -> None:
    with pytest.raises(ValidationError) as exc_info:
        TicketClose(outcome=TicketOutcome.SUCCESS, actor=actor, comment=comment)
    assert exc_info.value.errors()[0]["loc"] == (field,)
    assert exc_info.value.errors()[0]["type"] == "string_too_long"


def test_ticket_close_accepts_length_limits_after_trimming() -> None:
    payload = TicketClose(
        outcome=TicketOutcome.SUCCESS, actor=" " + "x" * 100 + " ", comment="x" * 1000
    )
    assert payload.actor == "x" * 100
    assert payload.comment == "x" * 1000


def test_ticket_close_comment_defaults_to_none() -> None:
    assert TicketClose(outcome=TicketOutcome.SUCCESS, actor="reviewer").comment is None


@pytest.mark.parametrize("comment", [None, "", " ", "\t\n"])
def test_ticket_close_blank_comment_is_none(comment: str | None) -> None:
    assert (
        TicketClose(
            outcome=TicketOutcome.SUCCESS, actor="reviewer", comment=comment
        ).comment
        is None
    )


def test_ticket_close_preserves_nonblank_comment() -> None:
    comment = "  Ready to deploy.  "
    assert (
        TicketClose(
            outcome=TicketOutcome.SUCCESS, actor="reviewer", comment=comment
        ).comment
        == comment
    )


@pytest.mark.parametrize("outcome", ["success", "failure"])
def test_ticket_close_converts_outcome_to_enum(outcome: str) -> None:
    payload = TicketClose.model_validate({"actor": "deployer", "outcome": outcome})
    assert payload.outcome is TicketOutcome(outcome)


@pytest.mark.parametrize(
    ("outcome_fields", "error_type"),
    [({}, "missing"), ({"outcome": None}, "enum"), ({"outcome": "unknown"}, "enum")],
)
def test_ticket_close_requires_valid_outcome(
    outcome_fields: dict[str, object],
    error_type: str,
) -> None:
    with pytest.raises(ValidationError) as exc_info:
        TicketClose.model_validate({"actor": "deployer", **outcome_fields})
    assert exc_info.value.errors()[0]["loc"] == ("outcome",)
    assert exc_info.value.errors()[0]["type"] == error_type


def test_ticket_reject_trims_actor() -> None:
    payload = TicketReject(actor="  reviewer  ")
    assert payload.actor == "reviewer"


@pytest.mark.parametrize("actor", ["", " ", "\t\n"])
def test_ticket_reject_rejects_blank_actor(actor: str) -> None:
    with pytest.raises(ValidationError) as exc_info:
        TicketReject(actor=actor)
    assert exc_info.value.errors()[0]["loc"] == ("actor",)
    assert exc_info.value.errors()[0]["type"] == "string_too_short"


def test_ticket_reject_requires_actor() -> None:
    with pytest.raises(ValidationError) as exc_info:
        TicketReject.model_validate({})
    assert exc_info.value.errors()[0]["loc"] == ("actor",)
    assert exc_info.value.errors()[0]["type"] == "missing"


@pytest.mark.parametrize(
    ("actor", "comment", "field"),
    [("x" * 101, None, "actor"), ("reviewer", "x" * 1001, "comment")],
)
def test_ticket_reject_rejects_exceeded_limits(
    actor: str, comment: str | None, field: str
) -> None:
    with pytest.raises(ValidationError) as exc_info:
        TicketReject(actor=actor, comment=comment)
    assert exc_info.value.errors()[0]["loc"] == (field,)
    assert exc_info.value.errors()[0]["type"] == "string_too_long"


def test_ticket_reject_accepts_length_limits_after_trimming() -> None:
    payload = TicketReject(actor=" " + "x" * 100 + " ", comment="x" * 1000)
    assert payload.actor == "x" * 100
    assert payload.comment == "x" * 1000


def test_ticket_reject_comment_defaults_to_none() -> None:
    assert TicketReject(actor="reviewer").comment is None


@pytest.mark.parametrize("comment", [None, "", " ", "\t\n"])
def test_ticket_reject_blank_comment_is_none(comment: str | None) -> None:
    assert TicketReject(actor="reviewer", comment=comment).comment is None


def test_ticket_reject_preserves_nonblank_comment() -> None:
    comment = "  Ready to deploy.  "
    assert TicketReject(actor="reviewer", comment=comment).comment == comment


def test_ticket_cancel_trims_actor() -> None:
    payload = TicketCancel(actor="  reviewer  ")
    assert payload.actor == "reviewer"


@pytest.mark.parametrize("actor", ["", " ", "\t\n"])
def test_ticket_cancel_rejects_blank_actor(actor: str) -> None:
    with pytest.raises(ValidationError) as exc_info:
        TicketCancel(actor=actor)
    assert exc_info.value.errors()[0]["loc"] == ("actor",)
    assert exc_info.value.errors()[0]["type"] == "string_too_short"


def test_ticket_cancel_requires_actor() -> None:
    with pytest.raises(ValidationError) as exc_info:
        TicketCancel.model_validate({})
    assert exc_info.value.errors()[0]["loc"] == ("actor",)
    assert exc_info.value.errors()[0]["type"] == "missing"


@pytest.mark.parametrize(
    ("actor", "comment", "field"),
    [("x" * 101, None, "actor"), ("reviewer", "x" * 1001, "comment")],
)
def test_ticket_cancel_rejects_exceeded_limits(
    actor: str, comment: str | None, field: str
) -> None:
    with pytest.raises(ValidationError) as exc_info:
        TicketCancel(actor=actor, comment=comment)
    assert exc_info.value.errors()[0]["loc"] == (field,)
    assert exc_info.value.errors()[0]["type"] == "string_too_long"


def test_ticket_cancel_accepts_length_limits_after_trimming() -> None:
    payload = TicketCancel(actor=" " + "x" * 100 + " ", comment="x" * 1000)
    assert payload.actor == "x" * 100
    assert payload.comment == "x" * 1000


def test_ticket_cancel_comment_defaults_to_none() -> None:
    assert TicketCancel(actor="reviewer").comment is None


@pytest.mark.parametrize("comment", [None, "", " ", "\t\n"])
def test_ticket_cancel_blank_comment_is_none(comment: str | None) -> None:
    assert TicketCancel(actor="reviewer", comment=comment).comment is None


def test_ticket_cancel_preserves_nonblank_comment() -> None:
    comment = "  Ready to deploy.  "
    assert TicketCancel(actor="reviewer", comment=comment).comment == comment
