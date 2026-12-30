"""LangGraph tool-use loop over MCP tools.

  decide -> (tool) act -> decide ... -> (final | step limit) -> END

Read tools run immediately. WRITE tools are never executed here: they become proposals that a
human approves later. The loop is bounded by MAX_AGENT_STEPS.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import date
from functools import partial
from typing import Any, TypedDict

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph

from productivity_assistant import prompts
from productivity_assistant.hub import McpHub, ToolError
from productivity_assistant.schemas import AgentDecision, ToolStep

Propose = Callable[[str, dict, str], int]
MAX_OBS_CHARS = 1800


class ChatState(TypedDict, total=False):
    question: str
    today: date
    decision: AgentDecision
    observations: list[str]
    steps: list[ToolStep]
    proposal_ids: list[int]
    answer: str


class ChatDeps(TypedDict):
    llm: Any
    hub: McpHub
    propose: Propose
    max_steps: int


def describe_write(tool: str, args: dict) -> str:
    if tool == "tasks.create_task":
        due = f", due {args['due']}" if args.get("due") else ""
        return f'Create task "{args.get("title", "")}"{due} (priority {args.get("priority", 3)})'
    if tool == "tasks.complete_task":
        return f"Mark task #{args.get('task_id')} as done"
    if tool == "calendar.create_event":
        return f'Create event "{args.get("title", "")}" {args.get("start", "")} to {args.get("end", "")}'
    return f"{tool} {json.dumps(args)}"


async def decide(state: ChatState, d: ChatDeps) -> dict:
    steps_left = d["max_steps"] - len(state["steps"])
    system, user = prompts.agent(
        state["question"], state["today"], d["hub"].catalog(), state["observations"], steps_left
    )
    chain = d["llm"].with_structured_output(AgentDecision)
    decision = await _ainvoke(chain, [SystemMessage(content=system), HumanMessage(content=user)])
    return {"decision": decision}


async def _ainvoke(chain: Any, messages: list) -> Any:
    if hasattr(chain, "ainvoke"):
        return await chain.ainvoke(messages)
    return chain.invoke(messages)


async def act(state: ChatState, d: ChatDeps) -> dict:
    dec = state["decision"]
    steps, obs = list(state["steps"]), list(state["observations"])
    pids = list(state.get("proposal_ids", []))
    try:
        args = json.loads(dec.args_json or "{}")
        if not isinstance(args, dict):
            raise ValueError("arguments must be a JSON object")
    except ValueError as exc:
        steps.append(ToolStep(tool=dec.tool, args={}, ok=False, result=f"bad arguments: {exc}"))
        obs.append(f"{dec.tool}({dec.args_json}) => ERROR bad arguments: {exc}")
        return {"steps": steps, "observations": obs}

    info = d["hub"].tools.get(dec.tool)
    key = f"{dec.tool}({json.dumps(args, sort_keys=True)})"
    if info is None:
        result, ok = f"ERROR unknown tool '{dec.tool}'", False
    elif any(s.ok and f"{s.tool}({json.dumps(s.args, sort_keys=True)})" == key for s in steps):
        result, ok = "ERROR already called with these arguments; use the earlier result", False
    elif info.write:
        summary = describe_write(dec.tool, args)
        pid = d["propose"](dec.tool, args, summary)
        pids.append(pid)
        result, ok = f"QUEUED: {summary} (proposal #{pid}, waiting for the user's approval)", True
    else:
        try:
            data = await d["hub"].call(dec.tool, args, origin="chat")
            result, ok = json.dumps(data, default=str), True
        except ToolError as exc:
            result, ok = f"ERROR {exc}", False
    steps.append(ToolStep(tool=dec.tool, args=args, ok=ok, result=result[:600]))
    obs.append(f"{dec.tool}({json.dumps(args)}) => {result[:MAX_OBS_CHARS]}")
    return {"steps": steps, "observations": obs, "proposal_ids": pids}


async def finalize(state: ChatState, d: ChatDeps) -> dict:
    dec = state["decision"]
    if dec.action == "final" and dec.answer.strip():
        return {"answer": dec.answer.strip()}
    # Step limit reached without a final answer: ask once more, forcing a conclusion.
    system, user = prompts.agent(
        state["question"], state["today"], d["hub"].catalog(), state["observations"], 0
    )
    chain = d["llm"].with_structured_output(AgentDecision)
    final = await _ainvoke(chain, [SystemMessage(content=system + "\nYou MUST answer now (action='final')."),
                                   HumanMessage(content=user)])  # fmt: skip
    return {"answer": final.answer.strip() or "I could not complete that within the step limit."}


def route(state: ChatState, d: ChatDeps) -> str:
    if state["decision"].action == "final":
        return "finalize"
    return "finalize" if len(state["steps"]) >= d["max_steps"] else "act"


def build_chat_graph(deps: ChatDeps):
    g = StateGraph(ChatState)
    g.add_node("decide", partial(decide, d=deps))
    g.add_node("act", partial(act, d=deps))
    g.add_node("finalize", partial(finalize, d=deps))
    g.add_edge(START, "decide")
    g.add_conditional_edges("decide", partial(route, d=deps), ["act", "finalize"])
    g.add_conditional_edges("act", lambda s: "decide", ["decide"])
    g.add_edge("finalize", END)
    return g.compile()
