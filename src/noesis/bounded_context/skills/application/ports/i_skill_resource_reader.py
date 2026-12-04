"""Port: read the guides and skill stubs this version ships."""

import abc


class ISkillResourceReader(abc.ABC):
    """Reads the packaged skill resources."""

    @abc.abstractmethod
    def read_guides(self) -> dict[str, str]:
        """The guides: Markdown content by guide name."""
        ...

    @abc.abstractmethod
    def read_references(self, guide: str) -> dict[str, str]:
        """A guide's references: Markdown by reference name; empty if it has none."""
        ...

    @abc.abstractmethod
    def read_stubs(self) -> dict[str, str]:
        """The skill stubs: `SKILL.md` content by skill name."""
        ...
