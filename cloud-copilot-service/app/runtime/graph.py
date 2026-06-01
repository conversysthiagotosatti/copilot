"""LangGraph enterprise agent runtime — graph orchestration."""

from __future__ import annotations

import time
from typing import Literal

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, StateGraph

from app.runtime.agents import (
    AuditAgent,
    FinOpsRuntimeAgent,
    IntentRuntimeAgent,
    ObservabilityRuntimeAgent,
    PlannerRuntimeAgent,
    RagRuntimeAgent,
    SecurityRuntimeAgent,
    ToolExecutionRuntimeAgent,
    JudgeRuntimeAgent,
    ValidationRuntimeAgent,
)
from app.runtime.agent_telemetry import report_runtime_agent_node
from app.runtime.risk import requires_approval, should_block
from app.runtime.state import AgentRuntimeState

_intent = IntentRuntimeAgent()
_security = SecurityRuntimeAgent()
_planner = PlannerRuntimeAgent()
_rag = RagRuntimeAgent()
_tools = ToolExecutionRuntimeAgent()
_judge = JudgeRuntimeAgent()
_validation = ValidationRuntimeAgent()
_finops = FinOpsRuntimeAgent()
_observability = ObservabilityRuntimeAgent()
_audit = AuditAgent()


async def intent_node(state: AgentRuntimeState) -> AgentRuntimeState:
    t0 = time.perf_counter()
    result = await _intent.run(state)
    await report_runtime_agent_node(
        agent_name="intent", state=state, result=result, started_at=t0,
        success=not bool(result.get("blocked")),
    )
    return {
        **state,
        "intent_result": result,
        "requires_rag": bool(result.get("requires_rag")),
        "requires_tools": bool(result.get("requires_tools")),
        "risk_level": result.get("risk", "low"),
        "blocked": bool(result.get("blocked")),
        "block_reason": result.get("block_reason"),
        "messages": [{"role": "system", "content": f"intent={result.get('intent')}"}],
        "telemetry": {"intent_ms": time.perf_counter()},
    }


async def security_node(state: AgentRuntimeState) -> AgentRuntimeState:
    t0 = time.perf_counter()
    result = await _security.run(state)
    blocked = bool(result.get("blocked")) or state.get("blocked", False)
    await report_runtime_agent_node(
        agent_name="security", state=state, result=result, started_at=t0, success=not blocked,
    )
    flags = list(state.get("security_flags", [])) + list(result.get("flags", []))
    risk = result.get("risk") or state.get("risk_level", "low")
    return {
        **state,
        "security_result": result,
        "security_flags": flags,
        "risk_level": risk,
        "blocked": blocked,
        "block_reason": state.get("block_reason") or (
            "security_policy" if blocked else None
        ),
    }


async def planner_node(state: AgentRuntimeState) -> AgentRuntimeState:
    t0 = time.perf_counter()
    result = await _planner.run(state)
    await report_runtime_agent_node(agent_name="planner", state=state, result=result, started_at=t0)
    return {
        **state,
        "planner_result": result,
        "execution_plan": result.get("steps", []),
    }


async def rag_node(state: AgentRuntimeState) -> AgentRuntimeState:
    t0 = time.perf_counter()
    result = await _rag.run(state)
    await report_runtime_agent_node(agent_name="rag", state=state, result=result, started_at=t0)
    ctx_items = [{"type": "rag", **c} for c in result.get("context", [])]
    return {
        **state,
        "rag_result": result,
        "context": ctx_items,
    }


async def finops_node(state: AgentRuntimeState) -> AgentRuntimeState:
    t0 = time.perf_counter()
    result = await _finops.run(state)
    await report_runtime_agent_node(agent_name="finops", state=state, result=result, started_at=t0)
    return {**state, "finops_result": result}


async def approval_gate_node(state: AgentRuntimeState) -> AgentRuntimeState:
    """Marks workflow as awaiting human approval (checkpoint interrupt)."""
    destructive = bool((state.get("planner_result") or {}).get("steps"))
    needs = requires_approval(
        state.get("risk_level", "low"),
        destructive_tool=state.get("requires_tools", False),
    )
    if not needs:
        return {**state, "awaiting_approval": False, "approval_status": "auto"}
    return {
        **state,
        "awaiting_approval": True,
        "approval_status": "pending",
        "status": "awaiting_approval",
    }


async def tools_node(state: AgentRuntimeState) -> AgentRuntimeState:
    if state.get("awaiting_approval") and state.get("approval_status") != "approved":
        return state
    t0 = time.perf_counter()
    result = await _tools.run(state)
    await report_runtime_agent_node(agent_name="tools", state=state, result=result, started_at=t0)
    return {
        **state,
        "tool_results": [{"tool": r.get("tool"), "output": r} for r in result.get("results", [])],
        "artifacts": [{"agent": "tools", "data": result}],
    }


async def judge_node(state: AgentRuntimeState) -> AgentRuntimeState:
    t0 = time.perf_counter()
    result = await _judge.run(state)
    await report_runtime_agent_node(
        agent_name="judge",
        state=state,
        result=result,
        started_at=t0,
        success=not bool(result.get("blocked")),
    )
    return {
        **state,
        "judge_result": result.get("judge_result"),
        "blocked": bool(result.get("blocked")),
        "block_reason": result.get("block_reason"),
        "awaiting_approval": bool(result.get("awaiting_approval")),
        "status": result.get("status", state.get("status")),
    }


async def validation_node(state: AgentRuntimeState) -> AgentRuntimeState:
    t0 = time.perf_counter()
    result = await _validation.run(state)
    status = "completed" if result.get("compliant") else "validation_failed"
    await report_runtime_agent_node(
        agent_name="validation",
        state=state,
        result={**result, "status": status},
        started_at=t0,
        success=bool(result.get("compliant")),
    )
    return {**state, "validation_result": result, "status": status}


async def observability_node(state: AgentRuntimeState) -> AgentRuntimeState:
    t0 = time.perf_counter()
    result = await _observability.run(state)
    await report_runtime_agent_node(agent_name="observability", state=state, result=result, started_at=t0)
    tel = dict(state.get("telemetry") or {})
    tel.update(result)
    return {**state, "telemetry": tel}


async def audit_node(state: AgentRuntimeState) -> AgentRuntimeState:
    t0 = time.perf_counter()
    result = await _audit.run(state)
    await report_runtime_agent_node(agent_name="audit", state=state, result=result, started_at=t0)
    return {**state, "audit_result": result}


async def finalize_node(state: AgentRuntimeState) -> AgentRuntimeState:
    if state.get("blocked"):
        response = (
            state.get("block_reason")
            or "Solicitação bloqueada pela política de segurança."
        )
        return {**state, "status": "blocked", "response": response}

    if state.get("awaiting_approval") and state.get("approval_status") == "pending":
        return {
            **state,
            "status": "awaiting_approval",
            "response": "Aguardando aprovação para executar ferramentas destrutivas.",
        }

    judge = state.get("judge_result") or {}
    if judge.get("decision", {}).get("blocked") or state.get("status") == "judge_blocked":
        return {
            **state,
            "status": "judge_blocked",
            "response": state.get("block_reason")
            or state.get("response")
            or "Bloqueado pela Judge Layer.",
        }

    validation = state.get("validation_result") or {}
    if not validation.get("compliant", True):
        return {
            **state,
            "status": "validation_failed",
            "response": f"Validação falhou: {validation.get('issues')}",
        }

    wf = (state.get("planner_result") or {}).get("workflow_type", "generic")
    return {
        **state,
        "status": "completed",
        "response": (
            f"Workflow '{wf}' concluído. "
            f"RAG={'sim' if state.get('requires_rag') else 'não'}, "
            f"tools={'sim' if state.get('requires_tools') else 'não'}."
        ),
    }


def route_after_security(state: AgentRuntimeState) -> Literal["blocked", "planner"]:
    if state.get("blocked") or should_block(state.get("risk_level", "low")):
        return "blocked"
    return "planner"


def route_after_planner(state: AgentRuntimeState) -> Literal["rag", "finops"]:
    if state.get("requires_rag"):
        return "rag"
    return "finops"


def route_after_finops(state: AgentRuntimeState) -> Literal["approval", "tools", "judge", "validation"]:
    if state.get("requires_tools"):
        if requires_approval(state.get("risk_level", "low"), destructive_tool=True):
            return "approval"
        return "tools"
    if state.get("response"):
        return "judge"
    return "validation"


def route_after_approval(state: AgentRuntimeState) -> Literal["tools", "validation"]:
    if state.get("approval_status") == "approved":
        return "tools"
    if state.get("awaiting_approval"):
        return "validation"
    return "tools"


def build_agent_runtime_graph() -> StateGraph:
    graph = StateGraph(AgentRuntimeState)

    graph.add_node("intent", intent_node)
    graph.add_node("security", security_node)
    graph.add_node("planner", planner_node)
    graph.add_node("rag", rag_node)
    graph.add_node("finops", finops_node)
    graph.add_node("approval", approval_gate_node)
    graph.add_node("tools", tools_node)
    graph.add_node("judge", judge_node)
    graph.add_node("validation", validation_node)
    graph.add_node("observability", observability_node)
    graph.add_node("audit", audit_node)
    graph.add_node("finalize", finalize_node)
    graph.add_node("blocked_end", finalize_node)

    graph.set_entry_point("intent")
    graph.add_edge("intent", "security")
    graph.add_conditional_edges(
        "security",
        route_after_security,
        {"blocked": "blocked_end", "planner": "planner"},
    )
    graph.add_conditional_edges(
        "planner",
        route_after_planner,
        {"rag": "rag", "finops": "finops"},
    )
    graph.add_edge("rag", "finops")
    graph.add_conditional_edges(
        "finops",
        route_after_finops,
        {"approval": "approval", "tools": "tools", "judge": "judge", "validation": "validation"},
    )
    graph.add_conditional_edges(
        "approval",
        route_after_approval,
        {"tools": "tools", "judge": "judge", "validation": "validation"},
    )
    graph.add_edge("tools", "judge")
    graph.add_edge("judge", "validation")
    graph.add_edge("validation", "observability")
    graph.add_edge("observability", "audit")
    graph.add_edge("audit", "finalize")
    graph.add_edge("finalize", END)
    graph.add_edge("blocked_end", END)

    return graph


def compile_runtime_graph(*, checkpointer: MemorySaver | None = None):
    cp = checkpointer or MemorySaver()
    graph = build_agent_runtime_graph()
    # Approvals handled via approval_gate + Postgres checkpoint (no global interrupt).
    return graph.compile(checkpointer=cp)
