"""Read one packaged guide, or one of its references (`skills get`)."""

from collections.abc import Iterable

from noesis.bounded_context.skills.application.dtos import SkillGuideDto, SkillGuideReferenceDto
from noesis.bounded_context.skills.application.ports import ISkillResourceReader
from noesis.exceptions import SkillGuideNotFoundError
from noesis.shared_kernel.application.handlers import IHandler
from noesis.shared_kernel.domain import JsonValue
from noesis.utils import FrozenObject

from .guide_title import guide_references, guide_title, reference_name, reference_path


class GetSkillGuideQuery(FrozenObject):
    """Ask for one guide, or one of its references.

    Attributes:
        name: Guide name, e.g. `noesis`.
        reference: `references/<name>.md` (as the References table shows it) or a bare `<name>`;
            `None` serves the kernel.
    """

    name: str
    reference: str | None = None


class GetSkillGuideHandler(IHandler[GetSkillGuideQuery, SkillGuideDto]):
    """Returns a guide's kernel, or one reference, with the guide's references."""

    def __init__(self, *, resources: ISkillResourceReader) -> None:
        self._resources: ISkillResourceReader = resources

    async def handle(self, action: GetSkillGuideQuery) -> SkillGuideDto:
        """Read a guide or one of its references.

        Raises:
            SkillGuideNotFoundError: This version ships no guide, or no reference, of that name.
        """
        guides: dict[str, str] = self._resources.read_guides()
        if action.name not in guides:
            raise SkillGuideNotFoundError(
                f"No guide named {action.name!r}.",
                {"available": _names(guides)},
                next_steps=["Run `noesis skills list`."],
            )
        raw: dict[str, str] = self._resources.read_references(action.name)
        references: tuple[SkillGuideReferenceDto, ...] = guide_references(raw)
        if action.reference is None:
            kernel: str = guides[action.name]
            return SkillGuideDto(
                name=action.name,
                title=guide_title(kernel),
                content=kernel,
                references=references,
            )
        name: str = reference_name(action.reference)
        if name not in raw:
            raise SkillGuideNotFoundError(
                f"Guide {action.name!r} has no reference {action.reference!r}.",
                {"available": _names(reference_path(stem) for stem in raw)},
                next_steps=[
                    f"Run `noesis skills get {action.name}` and read its References table."
                ],
            )
        content: str = raw[name]
        return SkillGuideDto(
            name=action.name,
            title=guide_title(content),
            content=content,
            reference=reference_path(name),
            references=references,
        )


def _names(names: Iterable[str]) -> list[JsonValue]:
    available: list[JsonValue] = []
    available.extend(sorted(names))  # list[str] is not a list[JsonValue]; extend is covariant
    return available
