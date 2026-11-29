"""
DataPilot: Self-Correcting Data Analyst - Streamlit chat app.

Run (inside the activated venv):  python -m streamlit run app.py
"""

import asyncio
import os
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path

import pandas as pd
import streamlit as st
from autogen_agentchat.base import TaskResult
from autogen_agentchat.messages import BaseChatMessage
from autogen_ext.models.openai import OpenAIChatCompletionClient
from dotenv import load_dotenv

from datapilot.agents import MAX_MESSAGES, build_task, build_team, is_approval
from datapilot.report import export_pdf

load_dotenv()
ROOT = Path(__file__).parent
SANDBOX_ROOT = ROOT / "sandbox"

AVATARS = {"user": "🧑", "planner": "🗺️", "coder": "💻", "executor": "⚙️", "reviewer": "🔍"}

st.set_page_config(page_title="DataPilot", page_icon="📊", layout="wide")

# --------------------------------------------------------------------------
# Optional password gate (set APP_PASSWORD in .env when the app is online)
# --------------------------------------------------------------------------
if os.getenv("APP_PASSWORD"):
    if not st.session_state.get("authed"):
        st.title("📊 DataPilot")
        pw = st.text_input("Access code", type="password")
        if pw and pw == os.getenv("APP_PASSWORD"):
            st.session_state.authed = True
            st.rerun()
        elif pw:
            st.error("Wrong access code.")
        st.stop()

# --------------------------------------------------------------------------
# Session state
# --------------------------------------------------------------------------
ss = st.session_state
ss.setdefault("session_id", uuid.uuid4().hex[:8])
ss.setdefault("transcript", [])      # list of (source, text) for display
ss.setdefault("team_state", None)    # saved AutoGen team state -> follow-ups continue the same session
ss.setdefault("final_answer", None)
ss.setdefault("approved_by_human", False)
ss.setdefault("last_stdout", "")
ss.setdefault("stop_reason", "")
ss.setdefault("runs", 0)

work_dir = SANDBOX_ROOT / ss.session_id
data_path = work_dir / "data.csv"


def reset_session():
    shutil.rmtree(work_dir, ignore_errors=True)
    for k in ["session_id", "transcript", "team_state", "final_answer", "approved_by_human",
              "last_stdout", "stop_reason", "runs", "loaded_file"]:
        ss.pop(k, None)


# --------------------------------------------------------------------------
# Sidebar
# --------------------------------------------------------------------------
with st.sidebar:
    st.header("⚙️ Settings")
    if os.getenv("OPENAI_API_KEY"):
        st.success("OpenAI key loaded from .env")
    else:
        st.error("OPENAI_API_KEY missing in .env")
    model = st.text_input("Model", os.getenv("OPENAI_MODEL", "gpt-4o-mini"))
    mode_label = st.radio(
        "Team type",
        ["Smart routing (SelectorGroupChat)", "Round robin (RoundRobinGroupChat)"],
        help="Smart routing sends errors straight back to the Coder. Round robin is the basic version from the brief.",
    )
    mode = "smart" if mode_label.startswith("Smart") else "roundrobin"
    sandbox_type = "Docker container" if os.getenv("USE_DOCKER", "false").lower() == "true" else "local sandbox folder"
    st.caption(f"Code runs in: **{sandbox_type}**  \n`sandbox/{ss.session_id}/`")
    st.caption(f"Stops on **APPROVED** or after **{MAX_MESSAGES} messages**.")
    if st.button("🔄 New session", width="stretch"):
        reset_session()
        st.rerun()

st.title("📊 DataPilot")
st.caption("Ask a business question in plain English. Agents plan, write Python, run it, fix their own errors and answer with charts.")

# --------------------------------------------------------------------------
# 1. Upload data (CSV or Excel)
# --------------------------------------------------------------------------
uploaded = st.file_uploader("Upload your sales data (CSV or Excel)", type=["csv", "xlsx", "xls"])
if uploaded:
    work_dir.mkdir(parents=True, exist_ok=True)
    if uploaded.name.lower().endswith((".xlsx", ".xls")):
        sheets = pd.read_excel(uploaded, sheet_name=None)
        sheet = st.selectbox("Sheet to analyse", list(sheets)) if len(sheets) > 1 else list(sheets)[0]
        key = f"{uploaded.name}:{sheet}"
        if ss.get("loaded_file") != key:
            sheets[sheet].to_csv(data_path, index=False)
            ss.loaded_file = key
    else:
        if ss.get("loaded_file") != uploaded.name:
            data_path.write_bytes(uploaded.getvalue())
            ss.loaded_file = uploaded.name

if data_path.exists():
    df_preview = pd.read_csv(data_path, nrows=200)
    with st.expander(f"Data preview - {ss.get('loaded_file', 'data.csv')}", expanded=False):
        st.dataframe(df_preview.head(20), width="stretch")
else:
    st.info("Upload a CSV to start. Try sample_data/sales_2026.csv from this project.")


# --------------------------------------------------------------------------
# Rendering helpers
# --------------------------------------------------------------------------
def is_error(text: str) -> bool:
    t = text.lower()
    return "exited with an error" in t or "traceback" in t or "not approved" in t


def render(source: str, text: str):
    label = "You (User Proxy)" if source == "user" else source.capitalize()
    with st.chat_message(source if source == "user" else "assistant", avatar=AVATARS.get(source, "🤖")):
        st.markdown(f"**{label}**")
        if source == "executor":
            (st.error if is_error(text) else st.success)("ERROR" if is_error(text) else "OK")
            st.code(text[-3000:], language="text")
        elif source == "user":
            st.markdown(text.split("\n\nDataset details:")[0])  # hide the column dump
        else:
            st.markdown(text)


async def run_team(task: str, on_message):
    client = OpenAIChatCompletionClient(model=model, api_key=os.getenv("OPENAI_API_KEY"))
    team, executor = build_team(client, work_dir, mode=mode)
    if ss.team_state:
        await team.load_state(ss.team_state)   # continue the same conversation
    await executor.start()
    result = None
    try:
        async for item in team.run_stream(task=task):
            if isinstance(item, TaskResult):
                result = item
            elif isinstance(item, BaseChatMessage):
                on_message(item.source, item.to_text())
        ss.team_state = await team.save_state()
    finally:
        await executor.stop()
        await client.close()
    return result


# Show the conversation so far
for src, txt in ss.transcript:
    render(src, txt)

# --------------------------------------------------------------------------
# 2. Ask a question (first question or follow-up)
# --------------------------------------------------------------------------
placeholder = "Ask a follow-up question..." if ss.transcript else \
    "e.g. Which category had the biggest revenue drop in September vs August, and which region caused most of it?"
question = st.chat_input(placeholder, disabled=not data_path.exists() or not os.getenv("OPENAI_API_KEY"))
question = question or ss.pop("pending_question", None)  # set by the Continue button

if question:
    ss.final_answer, ss.approved_by_human = None, False
    task = build_task(question, data_path) if ss.runs == 0 else \
        f"Follow-up question from the user: {question}\n(Same data.csv as before. Update analysis.py to answer it.)"
    ss.run_started = time.time()

    def on_message(source, text):
        if source == "user":
            text = question
        ss.transcript.append((source, text))
        render(source, text)
        if source == "executor" and not is_error(text):
            ss.last_stdout = text
        if source == "reviewer" and is_approval(text):
            ss.final_answer = text.replace("APPROVED", "").strip()

    with st.spinner("Agents are working..."):
        try:
            result = asyncio.run(run_team(task, on_message))
            ss.stop_reason = result.stop_reason if result else ""
        except Exception as e:  # show API / network problems instead of crashing
            st.error(f"Run failed: {e}")
    ss.runs += 1
    st.rerun()

# --------------------------------------------------------------------------
# 3. Final answer, charts, files and human approval
# --------------------------------------------------------------------------
if ss.stop_reason:
    st.caption(f"Stop reason: {ss.stop_reason}")

if ss.transcript and not ss.final_answer and ss.stop_reason:
    st.warning(f"The Reviewer did not approve within {MAX_MESSAGES} messages. "
               "Click Continue to give the agents another round, or type a simpler question.")
    if st.button(f"▶️ Continue ({MAX_MESSAGES} more messages)"):
        ss.pending_question = ("Continue the same analysis. Run the Coder's latest script, fix any remaining "
                               "error or Reviewer feedback, and answer the original question only.")
        st.rerun()

if ss.final_answer:
    st.divider()
    st.subheader("✅ Answer")
    st.markdown(f"```\n{ss.final_answer}\n```")

    pngs = sorted(work_dir.glob("*.png"), key=lambda p: p.stat().st_mtime)
    if pngs:
        cols = st.columns(min(2, len(pngs)))
        for i, p in enumerate(pngs[-4:]):
            cols[i % len(cols)].image(str(p), caption=p.name, width="stretch")

    st.markdown("**Files**")
    dl = st.columns(4)
    script = work_dir / "analysis.py"
    if script.exists():
        dl[0].download_button("analysis.py", script.read_bytes(), "analysis.py")
    for i, p in enumerate(pngs[-2:]):
        dl[i + 1].download_button(p.name, p.read_bytes(), p.name, mime="image/png")
    pdf = export_pdf(ss.final_answer, pngs[-4:], work_dir / "datapilot_report.pdf")
    dl[3].download_button("PDF report", pdf.read_bytes(), "datapilot_report.pdf", mime="application/pdf")

    # Re-run check: does the saved analysis.py give exactly the same numbers?
    if script.exists() and st.button("🔁 Re-run analysis.py and compare numbers"):
        out = subprocess.run([sys.executable, "analysis.py"], cwd=work_dir, capture_output=True, text=True, timeout=120)
        if out.stdout.strip() and out.stdout.strip() == ss.last_stdout.strip():
            st.success("Same numbers as the agents' run ✅")
        else:
            st.warning("Output differs from the agents' run:")
            st.code(out.stdout or out.stderr, language="text")

    # Human in the loop (User Proxy): approve or ask a follow-up
    st.markdown("**Your decision (User Proxy)**")
    c1, c2 = st.columns([1, 3])
    if ss.approved_by_human:
        c1.success("You approved this answer.")
    elif c1.button("👍 Approve answer"):
        ss.approved_by_human = True
        st.rerun()
    c2.caption("Not happy? Type a follow-up question below - the same agent session continues.")