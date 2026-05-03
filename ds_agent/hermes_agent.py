from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any


LOCAL_SKILL_PATH = Path(__file__).with_name("SKILL.md")
DEFAULT_HERMES_TOOLSETS = ["ds_analysis", "delegation", "memory", "session_search"]


def load_local_skill() -> str:
    """Load the DS coordinator instructions from the local agent folder."""

    return LOCAL_SKILL_PATH.read_text(encoding="utf-8")


def build_hermes_user_message(question: str, caller_user_id: str = "demo.ds@example.com") -> str:
    skill = load_local_skill()
    return "\n\n".join(
        [
            "[DS Analysis Agent local skill instructions]",
            skill,
            "[Invocation]",
            f"caller_user_id: {caller_user_id}",
            f"question: {question}",
            "",
            "Run this through the Hermes coordinator pattern described above. "
            "Use `ds_context_build` first, then `delegate_task` for child analysts, "
            "then synthesize and call `ds_trace_get` with persist_to_hermes_memory=true "
            "so durable DS context lands in Hermes global memory.",
        ]
    )


@dataclass
class HermesDSAgentConfig:
    model: str = ""
    provider: str | None = None
    base_url: str | None = None
    api_key: str | None = None
    max_iterations: int = 60
    quiet_mode: bool = False


class HermesDSAgent:
    """Thin adapter that runs the DS agent through Hermes' AIAgent loop."""

    def __init__(self, config: HermesDSAgentConfig | None = None):
        self.config = config or HermesDSAgentConfig()

    def answer(self, question: str, caller_user_id: str = "demo.ds@example.com") -> str:
        from run_agent import AIAgent

        agent = AIAgent(
            base_url=self.config.base_url,
            api_key=self.config.api_key,
            provider=self.config.provider,
            model=self.config.model,
            max_iterations=self.config.max_iterations,
            enabled_toolsets=DEFAULT_HERMES_TOOLSETS,
            quiet_mode=self.config.quiet_mode,
            platform="cli",
            user_id=caller_user_id,
            user_name=caller_user_id,
        )
        return agent.chat(build_hermes_user_message(question, caller_user_id=caller_user_id))

    def run_conversation(self, question: str, caller_user_id: str = "demo.ds@example.com") -> dict[str, Any]:
        from run_agent import AIAgent

        agent = AIAgent(
            base_url=self.config.base_url,
            api_key=self.config.api_key,
            provider=self.config.provider,
            model=self.config.model,
            max_iterations=self.config.max_iterations,
            enabled_toolsets=DEFAULT_HERMES_TOOLSETS,
            quiet_mode=self.config.quiet_mode,
            platform="cli",
            user_id=caller_user_id,
            user_name=caller_user_id,
        )
        return agent.run_conversation(build_hermes_user_message(question, caller_user_id=caller_user_id))
