"""The approval gate: dangerous-command and write approval, and the prompts that ask a person.

- ``gate``: the command gate flow and per-session approval state.
- ``context``: who is asking, from where, under which ``approvals.*`` policy.
- ``floors``: pre-gate floors, decisions that never reach a prompt.
- ``smart``: the auxiliary-LLM risk verdict.
- ``prompt``: the CLI prompt and the plugin approval transport.
- ``gateway_wait``: the blocking gateway approval wait.
- ``human_wait``: per-session accounting of time spent waiting on a person.
- ``notify_lease``: the dispatch-owned approval transport for background children.
- ``provenance``: why a flagged command ran without a prompt.
- ``yolo``: the session ``/yolo`` toggle, restore and carry contract.
- ``clarify_gateway``: the gateway-side clarify queue; ``clarify_batch`` is a batch clarify's terminal result.
- ``slash_confirm``: the gateway-side slash-command confirmation prompt.
- ``human_input_hooks``: plugin observers for every wait on a person.
- ``write_approval``: the write-approval gate and pending store for memory and skill writes.
- ``threat_patterns``: content threat verdicts for memory, skill and context writes.
- ``detection``: dangerous-command detection (see its docstring).
"""
from hermes_agent.compat.loaded_modules import rebind_loaded_modules


from hermes_cli.config import MISSING  # Sentinel for missing config keys


rebind_loaded_modules(__name__)


# Explicitly re-export functions from write_approval module to avoid circular deps
try:
    from write_approval import (
        write_approval_enabled,
        _normalize_enabled,
        evaluate_gate,
        stage_write,
    )
except ImportError:  # Module not yet loaded in some contexts
    pass


__all__ = [
    "MISSING",               # Sentinel value for missing config keys  
    "write_approval_enabled", # Check if gate is enabled for subsystem
    "_normalize_enabled",     # Normalize config value to bool
    "evaluate_gate",          # Decide what to do with pending write
    "stage_write",            # Stage a write for approval
]

