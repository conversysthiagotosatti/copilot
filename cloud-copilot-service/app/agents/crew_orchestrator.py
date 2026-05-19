"""CrewAI multi-agent orchestration for complex cloud tasks."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from app.agents.base import AgentContext
from app.agents.capacity import CapacityAgent
from app.agents.finops import FinopsAgent
from app.agents.security import SecurityAgent
from app.agents.terraform import TerraformAgent
from app.agents.vm_architect import VmArchitectAgent
from app.config.logging import get_logger

logger = get_logger(__name__)


class CrewOrchestrator:
    """Coordinates specialized agents; uses CrewAI when available, else sequential async."""

    def __init__(self) -> None:
        self._agents = [
            VmArchitectAgent(),
            TerraformAgent(),
            SecurityAgent(),
            FinopsAgent(),
            CapacityAgent(),
        ]

    async def run_task(self, task: str, ctx: AgentContext) -> list[dict[str, Any]]:
        try:
            from crewai import Agent, Crew, Process, Task  # type: ignore

            crew_agents = []
            tasks = []
            for spec in self._agents:
                crew_agents.append(
                    Agent(
                        role=spec.name,
                        goal=f"Cloud copilot agent {spec.name} for tenant {ctx.tenant_id}",
                        backstory=f"Specialist agent: {spec.name}",
                        verbose=False,
                        allow_delegation=False,
                    )
                )
                tasks.append(
                    Task(
                        description=task,
                        expected_output="Grounded infrastructure recommendation (no hallucination).",
                        agent=crew_agents[-1],
                    )
                )
            crew = Crew(agents=crew_agents, tasks=tasks, process=Process.sequential, verbose=False)
            crew.kickoff()
            return [{"agent": a.name, "output": str(tasks[i].output or ""), "engine": "crewai"} for i, a in enumerate(self._agents)]
        except ImportError:
            logger.info("crewai_not_installed_using_sequential_agents")
        except Exception as exc:
            logger.warning("crewai_failed_fallback", error=str(exc))

        results: list[dict[str, Any]] = []
        for agent in self._agents:
            results.append(await agent.run(task, ctx))
        return results

    async def summarize(self, results: list[dict[str, Any]], tenant_id: UUID) -> dict[str, Any]:
        engine = "crewai" if any(r.get("engine") == "crewai" for r in results) else "sequential"
        return {"tenant_id": str(tenant_id), "agents": results, "engine": engine}
