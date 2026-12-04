"""`noesis skills` output."""

from .i_renderable_response import IRenderableResponse


class SkillGuideReferenceResponse(IRenderableResponse):
    """One reference of a guide, loaded only when its condition in the guide applies.

    Attributes:
        name: Reference path, `references/<name>.md` (what `skills get <guide> --reference` takes).
        title: First heading of the reference.
    """

    name: str
    title: str

    def render(self) -> str:
        return f"{self.name}  {self.title}"


class SkillGuideResponse(IRenderableResponse):
    """`noesis skills get`: one packaged guide or reference (also an entry of the listing).

    Attributes:
        name: Guide name (what `skills get` takes).
        title: First heading of the guide, or of the served reference.
        content: Kernel Markdown, or the reference's Markdown (empty in listings).
        reference: The reference served, as `references/<name>.md`; `null` for the kernel and in
            listings.
        references: Every reference of the guide, sorted by name.
    """

    name: str
    title: str
    content: str = ""
    reference: str | None = None
    references: tuple[SkillGuideReferenceResponse, ...] = ()

    def render(self) -> str:
        return self.content


class SkillGuideListResponse(IRenderableResponse):
    """`noesis skills list`: every packaged guide.

    Attributes:
        guides: The guides, by name.
    """

    guides: tuple[SkillGuideResponse, ...]

    def render(self) -> str:
        lines: list[str] = []
        for guide in self.guides:
            lines.append(f"{guide.name}  {guide.title}")
            lines += [f"  reference: {reference.render()}" for reference in guide.references]
        return "\n".join(lines)


class SkillInstallResponse(IRenderableResponse):
    """`noesis skills install|uninstall`: what happened to one agent skill stub.

    Attributes:
        name: Skill name (its folder under the skills directory).
        path: The `SKILL.md` written or removed.
        status: `created`, `updated` or `unchanged` (install); `removed` or `absent` (uninstall).
    """

    name: str
    path: str
    status: str

    def render(self) -> str:
        return f"{self.name}  {self.status}  {self.path}"


class SkillStatusResponse(IRenderableResponse):
    """`noesis skills status`: how one installed skill stub compares with this version's.

    Attributes:
        name: Skill name (its folder under the skills directory).
        path: The `SKILL.md` that was checked.
        status: `current`, `outdated` or `missing`.
        linked: Whether the skill folder is a symbolic link (installed by `npx skills add`).
        next_steps: The command that installs or refreshes it; empty when current.
    """

    name: str
    path: str
    status: str
    linked: bool = False
    next_steps: tuple[str, ...] = ()

    def render(self) -> str:
        source: str = " (linked)" if self.linked else ""
        lines: list[str] = [f"{self.name}  {self.status}  {self.path}{source}"]
        lines += [f"  next: {step}" for step in self.next_steps]
        return "\n".join(lines)


class SkillStatusListResponse(IRenderableResponse):
    """`noesis skills status`: every skill stub this version ships.

    Attributes:
        skills: One entry per skill.
    """

    skills: tuple[SkillStatusResponse, ...]

    def render(self) -> str:
        return "\n".join(skill.render() for skill in self.skills)


class SkillInstallListResponse(IRenderableResponse):
    """`noesis skills install|uninstall`: every skill stub this version ships.

    Attributes:
        skills: One entry per skill.
    """

    skills: tuple[SkillInstallResponse, ...]

    def render(self) -> str:
        return "\n".join(skill.render() for skill in self.skills)
