import pytest
from pydantic import ValidationError

from ticket_desk.tickets.schemas import TicketCreate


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
