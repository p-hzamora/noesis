"""First heading of a guide."""


def guide_title(content: str) -> str:
    """The text of the first Markdown heading, or `""` when there is none."""
    return next(
        (line.lstrip("# ").strip() for line in content.splitlines() if line.startswith("#")), ""
    )
