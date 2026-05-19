"""LangGraph StateGraph skeleton for multi-step cloud workflows."""

from typing import Annotated, Any, TypedDict
from uuid import UUID

from langgraph.graph import END, StateGraph

from app.agents.base import AgentContext
from app.agents.capacity import CapacityAgent
from app.agents.finops import FinopsAgent
from app.agents.kubernetes import KubernetesAgent
from app.agents.security import SecurityAgent
from app.agents.terraform import TerraformAgent
from app.agents.vm_architect import VmArchitectAgent


class CloudGraphState(TypedDict, total=False):
    tenant_id: str
    session_id: str
    task: str
    artifacts: Annotated[list[dict[str, Any]], "agent outputs"]


def _agent_ctx(state: CloudGraphState) -> AgentContext:
    return AgentContext(
        tenant_id=UUID(state["tenant_id"]),
        session_id=state.get("session_id", "unknown"),
    )


async def planner_node(state: CloudGraphState) -> CloudGraphState:
    ctx = _agent_ctx(state)
    vm = VmArchitectAgent()
    out = await vm.run(state.get("task", ""), ctx)
    arts = list(state.get("artifacts", []))
    arts.append(out)
    return {**state, "artifacts": arts}


async def terraform_node(state: CloudGraphState) -> CloudGraphState:
    ctx = _agent_ctx(state)
    tf = TerraformAgent()
    out = await tf.run(state.get("task", ""), ctx)
    arts = list(state.get("artifacts", []))
    arts.append(out)
    return {**state, "artifacts": arts}


async def security_node(state: CloudGraphState) -> CloudGraphState:
    ctx = _agent_ctx(state)
    sec = SecurityAgent()
    out = await sec.run(state.get("task", ""), ctx)
    arts = list(state.get("artifacts", []))
    arts.append(out)
    return {**state, "artifacts": arts}


async def finops_node(state: CloudGraphState) -> CloudGraphState:
    ctx = _agent_ctx(state)
    fo = FinopsAgent()
    out = await fo.run(state.get("task", ""), ctx)
    arts = list(state.get("artifacts", []))
    arts.append(out)
    return {**state, "artifacts": arts}


async def capacity_node(state: CloudGraphState) -> CloudGraphState:
    ctx = _agent_ctx(state)
    cap = CapacityAgent()
    out = await cap.run(state.get("task", ""), ctx)
    arts = list(state.get("artifacts", []))
    arts.append(out)
    return {**state, "artifacts": arts}


async def kubernetes_node(state: CloudGraphState) -> CloudGraphState:
    ctx = _agent_ctx(state)
    k8s = KubernetesAgent()
    out = await k8s.run(state.get("task", ""), ctx)
    arts = list(state.get("artifacts", []))
    arts.append(out)
    return {**state, "artifacts": arts}


def build_cloud_graph() -> StateGraph:
    graph = StateGraph(CloudGraphState)
    graph.add_node("plan", planner_node)
    graph.add_node("terraform", terraform_node)
    graph.add_node("security", security_node)
    graph.add_node("finops", finops_node)
    graph.add_node("capacity", capacity_node)
    graph.add_node("kubernetes", kubernetes_node)

    graph.set_entry_point("plan")
    graph.add_edge("plan", "terraform")
    graph.add_edge("terraform", "security")
    graph.add_edge("security", "finops")
    graph.add_edge("finops", "capacity")
    graph.add_edge("capacity", "kubernetes")
    graph.add_edge("kubernetes", END)
    return graph
