"""AEGIS policy engine (Phase 1 secure core).

Single decision point for tool execution. Models/agents propose; this
module decides. Risk levels (docs/v2/07): 0 answer, 1 read permitted,
2 edit designated workspace, 3 install/config (policy checks),
4 delete/publish sensitive (human approval), 5 unauthorised/destructive
(blocked). Approval threshold stays risk>=3 until Samuel changes it.
"""
from dataclasses import dataclass

APPROVAL_THRESHOLD = 3
BLOCKED_RISK = 5


@dataclass(frozen=True)
class Decision:
    outcome: str  # "allow" | "approval_required" | "blocked" | "halted"
    reason: str

    @property
    def allowed(self) -> bool:
        return self.outcome == "allow"


def decide_tool(tool: str, risk_level: int, *, execution_halted: bool = False) -> Decision:
    """Decide whether a proposed tool call may run now."""
    if execution_halted:
        return Decision("halted", "Emergency stop is active for this account")
    if risk_level >= BLOCKED_RISK:
        return Decision("blocked", f"{tool} is risk {risk_level}: blocked by policy")
    if risk_level >= APPROVAL_THRESHOLD:
        return Decision(
            "approval_required",
            f"{tool} is risk {risk_level}: action-bound human approval required",
        )
    return Decision("allow", f"{tool} is risk {risk_level}: within controlled autonomy")
