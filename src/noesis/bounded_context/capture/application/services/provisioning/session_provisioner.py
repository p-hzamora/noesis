"""Creates and switches on the capture session of a session that was never created."""

from noesis.bounded_context.capture.domain.entities import CaptureSession
from noesis.bounded_context.capture.domain.value_objects import SessionId
from noesis.shared_kernel.application.ports.clock import IClock


class SessionProvisioner:
    """Auto-enables capture for sessions that never chose either way.

    Attributes:
        auto_enable: Whether a never-created session is switched on (live mode).
    """

    def __init__(self, *, auto_enable: bool, clock: IClock) -> None:
        self._auto_enable: bool = auto_enable
        self._clock: IClock = clock

    def provision(
        self, session: CaptureSession | None, session_id: SessionId, repo_id: str | None
    ) -> CaptureSession | None:
        """The session to record into.

        An existing session is returned unchanged, so a session switched off explicitly stays
        off. Only a missing session is created, and only when auto-enable is on.

        Args:
            session: The stored session, or None when it was never created.
            session_id: Id the new session gets.
            repo_id: Repository the new session works in.

        Returns:
            `session`, a new enabled live session, or None (never created, auto-enable off).
        """
        if session is not None or not self._auto_enable:
            return session
        created = CaptureSession.create(session_id, now=self._clock.now(), repo_id=repo_id)
        created.enable(None, now=self._clock.now())
        return created
