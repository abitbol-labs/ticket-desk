import pytest
from pydantic import ValidationError

from ticket_desk.tickets.schemas import TicketApprove, TicketCreate


def test_ticket_create_trims_title_and_actor() -> None:
    payload = TicketCreate(title=" Test Title ", actor=" test-actor ")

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
        )


@pytest.mark.parametrize("comment", ["", " ", "   "])
def test_ticket_comment_whitespace_is_none(comment: str) -> None:
    payload = TicketCreate(
        title="Test title",
        actor="test-actor",
        comment=comment,
    )

    assert payload.comment is None


def test_ticket_comment_is_preserved() -> None:
    payload = TicketCreate(
        title="Test title",
        actor="test-actor",
        comment="test comment",
    )

    assert payload.comment == "test comment"


def test_ticket_description_and_comment_default_to_none() -> None:
    payload = TicketCreate(
        title="Test title",
        actor="test-actor",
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
