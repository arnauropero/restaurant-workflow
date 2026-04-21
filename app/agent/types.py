from dataclasses import dataclass, field
from typing import Callable, Awaitable


# Callable signature every tool executor must match
ToolExecutor = Callable[[str, dict], Awaitable[str]]


@dataclass
class AgentContext:
    """Everything the agent needs for a single run. Passed in, never mutated."""
    system_prompt: str
    history: list[dict]                     # Claude message dicts from conversation
    tool_executor: ToolExecutor
    enabled_tools: list[str] | None = None  # None = all tools active
    max_iterations: int = 10
    timeout_seconds: float = 55.0           # stay under Twilio's 60s retry window


@dataclass
class ToolCall:
    """Record of a single tool call made during the run."""
    tool_use_id: str
    name: str
    input: dict
    output: str
    is_error: bool = False
    duration_ms: float = 0.0


@dataclass
class AgentRun:
    """Full result of one agent loop execution."""
    reply: str
    tool_calls: list[ToolCall] = field(default_factory=list)
    iterations: int = 0
    timed_out: bool = False
    hit_iteration_limit: bool = False
    usage: dict = field(default_factory=lambda: {
        "input_tokens": 0,
        "output_tokens": 0,
        "cache_read_tokens": 0,
        "cache_write_tokens": 0,
    })

    @property
    def total_tokens(self) -> int:
        return self.usage["input_tokens"] + self.usage["output_tokens"]

    @property
    def succeeded(self) -> bool:
        return not self.timed_out and not self.hit_iteration_limit
