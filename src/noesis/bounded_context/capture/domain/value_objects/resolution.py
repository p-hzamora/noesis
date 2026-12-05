"""What reconciling pending commits with rewritten history decided."""

from collections.abc import Mapping
from types import MappingProxyType

from pydantic import Field, field_validator

from noesis.shared_kernel.domain.value_objects import ValueObject

from .commit_record import CommitRecord


class Resolution(ValueObject):
    """The pending commits after history was reconciled, oldest first.

    Attributes:
        kept: The new pending list: untouched commits and twins in the order of the old list.
        replaced: Old sha to the sha of the rewritten twin that took its place.
        superseded: Shas of unreachable commits that have no twin and left the pending work.
    """

    kept: tuple[CommitRecord, ...] = ()
    replaced: Mapping[str, str] = Field(default_factory=dict)
    superseded: tuple[str, ...] = ()

    @field_validator("replaced", mode="after")
    @classmethod
    def _freeze_replaced(cls, value: Mapping[str, str]) -> Mapping[str, str]:
        """Read-only view over a private copy, so no caller can mutate the value object."""
        return MappingProxyType(dict(value))

    @property
    def changed(self) -> bool:
        """Whether anything was replaced or superseded."""
        return bool(self.replaced or self.superseded)
