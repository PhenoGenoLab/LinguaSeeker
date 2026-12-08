"""Shared AgentScope agent construction for unattended pipeline stages.

Pipeline agents run without a person to answer permission prompts. AgentScope's
default mode parks a reply at ``finished_reason=None`` when a tool would ask for
confirmation, which silently stalls a stage. Every stage agent is therefore
built in ``DONT_ASK`` mode: tools that are not explicitly allowed are refused
instead of blocking.
"""

from __future__ import annotations

from typing import Any


def unattended_state() -> Any:
    """Return an AgentState whose permission mode never waits for a person."""
    from agentscope.permission import PermissionContext, PermissionMode
    from agentscope.state import AgentState

    return AgentState(permission_context=PermissionContext(mode=PermissionMode.DONT_ASK))


def allowed_tool(tool: Any, message: str) -> Any:
    """Wrap a plain function as a tool the stage may call without confirmation."""
    from agentscope.permission import PermissionBehavior, PermissionDecision
    from agentscope.tool import FunctionTool

    return FunctionTool(
        tool,
        permission=PermissionDecision(behavior=PermissionBehavior.ALLOW, message=message),
    )


def bounded_react_config(max_iters: int = 8) -> Any:
    """Return a ReAct loop budget sized for a bounded stage, not a chat agent.

    AgentScope's default is 50 iterations. A stage runs a fixed prompt, a few
    tools and one structured reply; a model that loops is a failure, and
    nothing unattended can stop it. ``exceed_max_iters`` ends the reply
    instead of spending the default budget.
    """
    from agentscope.agent import ReActConfig

    return ReActConfig(max_iters=max_iters)


__all__ = ["allowed_tool", "bounded_react_config", "unattended_state"]
