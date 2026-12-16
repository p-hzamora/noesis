"""Update-check adapters."""

from .git_checkout_inspector_adapter import GitCheckoutInspectorAdapter
from .install_record_reader import read_install_record

__all__ = ["GitCheckoutInspectorAdapter", "read_install_record"]
