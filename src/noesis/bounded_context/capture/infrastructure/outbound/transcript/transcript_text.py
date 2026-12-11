"""Goal and excerpt of a transcript, from the prose every agent transcript has."""

from collections.abc import Sequence

GOAL_CHARS: int = 300
EXCERPT_CHARS: int = 4000
EXCERPT_ITEM_CHARS: int = 600
NOT_RECORDED: str = "Not recorded"

type Prose = tuple[str, str]
"""`(role, text)`: something a person (`user`) or the assistant wrote."""


def goal_of(prose: Sequence[Prose]) -> str:
    """First real user prompt."""
    return next(
        (" ".join(text.split())[:GOAL_CHARS] for role, text in prose if role == "user"),
        NOT_RECORDED,
    )


def excerpt_of(prose: Sequence[Prose]) -> str:
    """User prompts and assistant prose, newest kept within the cap."""
    items: list[str] = [
        f"{'U' if role == 'user' else 'A'}: {' '.join(text.split())[:EXCERPT_ITEM_CHARS]}"
        for role, text in prose
    ]
    kept: list[str] = []
    size: int = 0
    for item in reversed(items):
        if size + len(item) > EXCERPT_CHARS:
            break
        kept.append(item)
        size += len(item)
    return "\n".join(reversed(kept))
