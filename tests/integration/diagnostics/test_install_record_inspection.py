"""The inspector outside a checkout: an install.sh-style install, read from its PEP 610 record."""

from pathlib import Path

import pytest
from tests.support.git_support import (
    GitWorld,
    git,
    git_direct_url,
    installed_package,
    isolate_git,
)

from noesis.diagnostics.application.enums import InstallSourceEnum, UpdateVerdictEnum
from noesis.diagnostics.application.policies import assess_update
from noesis.diagnostics.application.ports.updates import CheckoutSnapshot
from noesis.diagnostics.infrastructure.outbound.updates import (
    GitCheckoutInspectorAdapter,
    read_install_record,
)

pytestmark = pytest.mark.integration

TIMEOUT = 10.0


@pytest.fixture(autouse=True)
def _isolated_git(monkeypatch: pytest.MonkeyPatch) -> None:
    isolate_git(monkeypatch)


@pytest.fixture
def world(tmp_path: Path) -> GitWorld:
    return GitWorld(tmp_path / "w")


async def _inspect(package_dir: Path) -> CheckoutSnapshot:
    return await GitCheckoutInspectorAdapter(timeout_seconds=TIMEOUT).inspect(package_dir)


def _origin_url(world: GitWorld) -> str:
    return world.origin.resolve().as_uri()


async def test_a_git_install_at_the_branch_head_is_up_to_date(
    world: GitWorld, tmp_path: Path
) -> None:
    package_dir = installed_package(
        tmp_path / "site", git_direct_url(_origin_url(world), world.base)
    )

    snapshot = await _inspect(package_dir)

    assert snapshot.checkout is None and snapshot.install_source is InstallSourceEnum.GIT
    assert snapshot.local_sha == snapshot.remote_sha == world.base
    assert snapshot.remote_branch == "main"
    assert assess_update(snapshot).verdict is UpdateVerdictEnum.UP_TO_DATE


async def test_a_git_install_whose_branch_moved_is_behind(world: GitWorld, tmp_path: Path) -> None:
    package_dir = installed_package(
        tmp_path / "site", git_direct_url(_origin_url(world), world.base)
    )
    remote_sha: str = world.publish("new.txt")

    snapshot = await _inspect(package_dir)

    assert (snapshot.local_sha, snapshot.remote_sha) == (world.base, remote_sha)
    assert assess_update(snapshot).verdict is UpdateVerdictEnum.BEHIND


async def test_no_requested_revision_follows_the_default_branch(
    world: GitWorld, tmp_path: Path
) -> None:
    package_dir = installed_package(
        tmp_path / "site", git_direct_url(_origin_url(world), world.base, revision=None)
    )

    snapshot = await _inspect(package_dir)

    assert (snapshot.remote_branch, snapshot.remote_sha) == ("main", world.base)


async def test_an_annotated_tag_resolves_to_its_commit(world: GitWorld, tmp_path: Path) -> None:
    git(world.publisher, "tag", "-a", "v1", "-m", "v1")
    git(world.publisher, "push", "-q", "origin", "v1")
    package_dir = installed_package(
        tmp_path / "site", git_direct_url(_origin_url(world), world.base, revision="v1")
    )

    snapshot = await _inspect(package_dir)

    assert snapshot.remote_sha == world.base
    assert assess_update(snapshot).verdict is UpdateVerdictEnum.UP_TO_DATE


async def test_a_branch_is_matched_by_its_full_name(world: GitWorld, tmp_path: Path) -> None:
    world.publish("other.txt")
    git(world.publisher, "push", "-q", "origin", "HEAD:refs/heads/feature/main")
    git(world.publisher, "push", "-q", "origin", f"{world.base}:refs/heads/main", "--force")
    package_dir = installed_package(
        tmp_path / "site", git_direct_url(_origin_url(world), world.base)
    )

    assert (await _inspect(package_dir)).remote_sha == world.base


async def test_an_unreachable_origin_is_unknown(world: GitWorld, tmp_path: Path) -> None:
    package_dir = installed_package(
        tmp_path / "site", git_direct_url((tmp_path / "nowhere.git").as_uri(), world.base)
    )

    snapshot = await _inspect(package_dir)

    assert snapshot.remote_sha is None
    assessment = assess_update(snapshot)
    assert assessment.verdict is UpdateVerdictEnum.UNKNOWN
    assert "could not read origin's `main`" in assessment.reason


async def test_a_missing_branch_is_unknown(world: GitWorld, tmp_path: Path) -> None:
    package_dir = installed_package(
        tmp_path / "site", git_direct_url(_origin_url(world), world.base, revision="gone")
    )

    assert assess_update(await _inspect(package_dir)).verdict is UpdateVerdictEnum.UNKNOWN


@pytest.mark.parametrize(
    ("direct_url", "source"),
    [
        ({"url": "file:///src/noesis", "dir_info": {"editable": False}},
         InstallSourceEnum.LOCAL_FOLDER),
        ({"url": "https://example.com/noesis.whl", "archive_info": {}}, InstallSourceEnum.ARCHIVE),
        ({"url": "https://hg.example.com/noesis", "vcs_info": {"vcs": "hg", "commit_id": "1"}},
         InstallSourceEnum.OTHER_VCS),
        (None, InstallSourceEnum.INDEX),
        ({"url": "x"}, InstallSourceEnum.UNRECORDED),
    ],
)  # fmt: skip
async def test_a_non_git_install_is_unknown_without_a_network_call(
    tmp_path: Path, direct_url: dict[str, object] | None, source: InstallSourceEnum
) -> None:
    package_dir = installed_package(tmp_path / "site", direct_url)

    snapshot = await GitCheckoutInspectorAdapter(
        timeout_seconds=TIMEOUT, git_bin=str(tmp_path / "no-git")
    ).inspect(package_dir)

    assert snapshot.install_source is source and snapshot.remote_sha is None
    assert assess_update(snapshot).verdict is UpdateVerdictEnum.UNKNOWN


def test_a_package_without_a_dist_info_beside_it_is_unrecorded(tmp_path: Path) -> None:
    (tmp_path / "noesis").mkdir()

    assert read_install_record(tmp_path / "noesis").install_source is InstallSourceEnum.UNRECORDED


def test_a_corrupt_record_is_unrecorded(tmp_path: Path) -> None:
    package_dir = installed_package(tmp_path / "site", {})
    (tmp_path / "site/noesis-0.2.0.dist-info/direct_url.json").write_text("{", encoding="utf-8")

    assert read_install_record(package_dir).install_source is InstallSourceEnum.UNRECORDED


def test_extras_count_only_when_all_their_requirements_are_installed(tmp_path: Path) -> None:
    package_dir = installed_package(
        tmp_path / "site",
        git_direct_url("https://example.com/noesis", "a" * 40),
        extras={"semantic": ("numpy", "onnx-runtime"), "dev": ("pytest",), "half": ("a", "b")},
        installed=("numpy", "Onnx_Runtime", "a"),
    )

    assert read_install_record(package_dir).installed_extras == ("semantic",)
