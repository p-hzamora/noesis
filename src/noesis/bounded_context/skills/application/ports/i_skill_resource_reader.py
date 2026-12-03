"""Port: read the guides and skill stubs this version ships."""

import abc


class ISkillResourceReader(abc.ABC):
    """Reads the packaged skill resources."""

    @abc.abstractmethod
    def read_guides(self) -> dict[str, str]:
        """The guides: Markdown content by guide name."""
        ...

    @abc.abstractmethod
    def read_topics(self, guide: str) -> dict[str, str]:
        """A guide's topics: raw Markdown (frontmatter included) by topic name; empty if none."""
        ...

    @abc.abstractmethod
    def read_stubs(self) -> dict[str, str]:
        """The skill stubs: `SKILL.md` content by skill name."""
        ...
