"""
DataPilot - the AutoGen team.

Planner  -> writes the analysis plan
Coder    -> writes analysis.py (pandas + matplotlib), fixes it on errors
Executor -> runs the code inside the sandbox folder (or Docker)
Reviewer -> checks the result; replies with the final answer + APPROVED, or sends feedback

Stops when the Reviewer says APPROVED or after MAX_MESSAGES messages.
"""

import os
import re
from pathlib import Path
from typing import Sequence

from autogen_agentchat.agents import (
    ApprovalRequest,
    ApprovalResponse,
    AssistantAgent,
    CodeExecutorAgent,
)
from autogen_agentchat.base import TerminationCondition
from autogen_agentchat.conditions import MaxMessageTermination, TextMentionTermination
from autogen_agentchat.messages import BaseAgentEvent, BaseChatMessage
from autogen_agentchat.teams import RoundRobinGroupChat, SelectorGroupChat
from autogen_core.models import ChatCompletionClient

MAX_MESSAGES = int(os.getenv("MAX_MESSAGES", "12"))

# --------------------------------------------------------------------------
# System messages: one clear job per agent
# --------------------------------------------------------------------------

PLANNER_PROMPT = """You are the Planner in a data-analysis team.
You receive a business question and the dataset's columns, types and sample rows.
Write a SHORT numbered plan (max 4 steps) that a Python coder can follow with pandas.
- Answer ONLY what the question asks. No extra analysis, no business strategy.
- Say exactly how to compute any derived column (e.g. revenue = units * unit_price * (1 - discount)),
  and that it must be created right after loading the data.
- Say which charts to make (max 2) and what each should show.
- Do NOT write code. Do NOT answer the question yourself.
If a plan already exists in the conversation, reply with ONE line telling the Coder what to fix next,
based on the latest error or Reviewer feedback."""

CODER_PROMPT = """You are the Coder. You write ONE complete Python script that follows the Planner's plan.
Rules:
- Return exactly one ```python code block. The FIRST line inside the block must be: # filename: analysis.py
- Read the data with pandas from the file 'data.csv' in the current folder (it is already there).
- Use only pandas, numpy and matplotlib. Start with: import matplotlib; matplotlib.use("Agg")
- Never use the internet, subprocess, os.system, shutil or file deletion.
- Print every number the answer needs to stdout with clear labels (e.g. 'Electronics Aug revenue: 1840000.00').
- Round money to 2 decimals. Show Indian amounts in lakh (L) as well when useful.
- Save each chart with plt.savefig('<short_name>.png', dpi=120, bbox_inches='tight'), then plt.close().
- EVERY chart must have a title, x-axis label and y-axis label, and the money axis must show units (e.g. 'Revenue (Rs)').
- Keep the script short (under 60 lines). Print only the numbers the question needs:
  no recommendations, no strategy text, no long loops of prints.
- At the end print the list of PNG files you saved.
When you receive an ERROR, read the traceback, fix the cause and send the FULL corrected script again
(start your reply with 'Fixed:' and one line explaining the fix).
When you receive Reviewer feedback, apply it and send the full script again."""

REVIEWER_PROMPT = """You are the Reviewer. You check the latest Executor output against the user's question.
Only these are reasons to reject:
1) The code failed or printed an error.
2) The printed output does not contain the numbers needed to answer the question.
3) A number is clearly wrong (NaN, negative revenue, impossible percentage).
4) A chart in the Coder's script has no title, no axis labels, or no units on the money axis.
Do NOT reject for style, wording, extra detail you would like, or business recommendations.
If the output answers the question, APPROVE it - a good-enough correct answer is the goal.

If a reason to reject exists: reply with 'FEEDBACK:' and at most 3 short, specific fixes for the Coder.
Never use the word A-P-P-R-O-V-E-D in feedback.

Otherwise reply in EXACTLY this format, using only numbers printed by the Executor:

ANSWER
<1-2 sentences with the exact numbers>

WHERE IT CAME FROM
<1-3 short lines explaining the cause / breakdown>

FILES
<png files> | analysis.py

SUGGESTED NEXT QUESTION
<one useful follow-up question>

APPROVED

The LAST line of an approval must be the single word APPROVED - never leave it out."""

# --------------------------------------------------------------------------
# Safety: a simple approval check before any code runs
# --------------------------------------------------------------------------

BLOCKED_PATTERNS = [
    r"\bsubprocess\b", r"os\.system", r"os\.remove", r"os\.unlink", r"shutil\.",
    r"\brmtree\b", r"\brequests\b", r"\burllib\b", r"\bsocket\b", r"__import__",
    r"\beval\(", r"\bexec\(", r"open\([^)]*['\"]/",  # opening absolute paths
]


def safety_check(request: ApprovalRequest) -> ApprovalResponse:
    """Block obviously dangerous code before it reaches the sandbox."""
    for pattern in BLOCKED_PATTERNS:
        if re.search(pattern, request.code):
            return ApprovalResponse(
                approved=False,
                reason=f"Blocked by DataPilot safety rule: pattern '{pattern}' is not allowed. "
                "Use only pandas, numpy and matplotlib on data.csv.",
            )
    return ApprovalResponse(approved=True, reason="Passed DataPilot safety check")


# --------------------------------------------------------------------------
# Code executor: local sandbox folder (default) or Docker
# --------------------------------------------------------------------------

def make_code_executor(work_dir: Path):
    work_dir.mkdir(parents=True, exist_ok=True)
    if os.getenv("USE_DOCKER", "false").lower() == "true":
        # Docker image must have pandas + matplotlib. Build it with: docker build -t datapilot-sandbox deploy/
        from autogen_ext.code_executors.docker import DockerCommandLineCodeExecutor

        return DockerCommandLineCodeExecutor(
            image=os.getenv("DOCKER_IMAGE", "datapilot-sandbox"),
            work_dir=work_dir,
            timeout=120,
        )
    from autogen_ext.code_executors.local import LocalCommandLineCodeExecutor

    # cleanup_temp_files=False keeps analysis.py in the folder so it can be downloaded and re-run
    return LocalCommandLineCodeExecutor(work_dir=work_dir, timeout=120, cleanup_temp_files=False)


# --------------------------------------------------------------------------
# Smart routing (stretch goal): picks the next speaker from what just happened
# --------------------------------------------------------------------------

def _is_error(text: str) -> bool:
    t = text.lower()
    return (
        "exited with an error" in t
        or "traceback (most recent call last)" in t
        or "not approved" in t
        or "no code blocks found" in t
        or "timeout" in t
    )


def smart_selector(messages: Sequence[BaseAgentEvent | BaseChatMessage]) -> str | None:
    chats = [m for m in messages if isinstance(m, BaseChatMessage)]
    if not chats:
        return "planner"
    last = chats[-1]
    if last.source == "user":
        return "planner"
    if last.source == "planner":
        return "coder"
    if last.source == "coder":
        return "executor"
    if last.source == "executor":
        # The agentic loop: error -> straight back to the Coder, success -> Reviewer
        return "coder" if _is_error(last.to_text()) else "reviewer"
    if last.source == "reviewer":
        return "coder"  # feedback goes back to the Coder
    return None


# --------------------------------------------------------------------------
# Build the team
# --------------------------------------------------------------------------

def build_team(model_client: ChatCompletionClient, work_dir: Path, mode: str = "smart"):
    """mode = 'roundrobin' (core brief) or 'smart' (stretch: SelectorGroupChat).
    Returns (team, code_executor). Call `await code_executor.start()` before running
    and `await code_executor.stop()` after (needed for Docker)."""
    code_executor = make_code_executor(work_dir)
    planner = AssistantAgent("planner", model_client=model_client, system_message=PLANNER_PROMPT,
                             description="Writes the step-by-step analysis plan.")
    coder = AssistantAgent("coder", model_client=model_client, system_message=CODER_PROMPT,
                           description="Writes and fixes the Python analysis script.")
    executor = CodeExecutorAgent(
        "executor",
        code_executor=code_executor,
        sources=["coder"],              # only runs code written by the Coder
        supported_languages=["python"],  # no shell scripts
        approval_func=safety_check,
        description="Runs the Coder's Python script in the sandbox and returns output or errors.",
    )
    reviewer = AssistantAgent("reviewer", model_client=model_client, system_message=REVIEWER_PROMPT,
                              description="Checks the result and replies APPROVED or sends feedback.")

    # Stop when the Reviewer approves. A complete answer block ("SUGGESTED NEXT QUESTION") also
    # counts as approval, because smaller models sometimes forget the final APPROVED line.
    termination: TerminationCondition = (
        TextMentionTermination("APPROVED", sources=["reviewer"])
        | TextMentionTermination("SUGGESTED NEXT QUESTION", sources=["reviewer"])
        | MaxMessageTermination(MAX_MESSAGES)
    )
    agents = [planner, coder, executor, reviewer]

    if mode == "roundrobin":
        return RoundRobinGroupChat(agents, termination_condition=termination), code_executor
    return SelectorGroupChat(
        agents,
        model_client=model_client,
        selector_func=smart_selector,
        allow_repeated_speaker=True,
        termination_condition=termination,
    ), code_executor


def is_approval(text: str) -> bool:
    """True when the Reviewer's message is a final answer (with or without the APPROVED line)."""
    return "APPROVED" in text or "SUGGESTED NEXT QUESTION" in text


def describe_dataset(csv_path: Path, max_rows: int = 5) -> str:
    """Column names, types and a few rows - this is all the LLM sees of the data."""
    import pandas as pd

    df = pd.read_csv(csv_path)
    lines = [f"File: data.csv  |  rows: {len(df):,}  |  columns: {len(df.columns)}", "Columns and types:"]
    lines += [f"- {c}: {t}" for c, t in df.dtypes.astype(str).items()]
    lines.append("Sample rows:")
    lines.append(df.head(max_rows).to_csv(index=False))
    return "\n".join(lines)


def build_task(question: str, csv_path: Path) -> str:
    return f"Business question: {question}\n\nDataset details:\n{describe_dataset(csv_path)}"