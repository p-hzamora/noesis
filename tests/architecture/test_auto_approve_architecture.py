"""Structural rules of the auto-approve feature that the import contracts cannot express (contract section 10).

Read with plain file access; nothing is imported or executed.
"""

from pathlib import Path

import pytest

pytestmark = pytest.mark.architecture

KNOWLEDGE: Path = Path(__file__).resolve().parents[2] / "src/noesis/bounded_context/knowledge"
INTERFACES: Path = Path(__file__).resolve().parents[2] / "src/noesis/interfaces/cli"


def test_the_policy_lives_in_the_domain_and_the_domain_holds_no_similarity_threshold() -> None:
    """Kind: new (D-001, D-002)"""
    assert (KNOWLEDGE / "domain/services/auto_approval_policy.py").is_file()

    offenders = [
        path.relative_to(KNOWLEDGE).as_posix()
        for path in (KNOWLEDGE / "domain").rglob("*.py")
        if "THRESHOLD" in path.read_text(encoding="utf-8")
    ]

    assert offenders == []


def test_the_reconciler_owns_the_thresholds_and_the_read_port_is_its_own_file() -> None:
    """Kind: new (D-003, D-004)"""
    reconciler = (KNOWLEDGE / "application/services/record_reconciler.py").read_text(
        encoding="utf-8"
    )

    assert "DUPLICATE_THRESHOLD" in reconciler and "RELATED_THRESHOLD" in reconciler
    assert (
        KNOWLEDGE / "application/ports/read_repositories/i_auto_approval_read_repository.py"
    ).is_file()


def test_the_cli_composes_auto_approve_in_its_own_builder() -> None:
    """Kind: new (D-009)"""
    assert (INTERFACES / "bootstrap/auto_approve_handlers_builder.py").is_file()
