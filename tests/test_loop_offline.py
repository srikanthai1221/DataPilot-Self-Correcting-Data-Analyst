"""
Offline test of the agentic loop - no API key, no cost.
A scripted (fake) LLM makes a mistake on purpose, so we can prove:
  1. the Executor really runs code in the sandbox and returns the error,
  2. the Coder gets the error and the fixed code runs,
  3. the Reviewer can send work back, and the run stops on APPROVED,
  4. a runaway conversation stops at 12 messages.

Run from the project folder:  python -m pytest -q tests
"""

import asyncio
import shutil
from pathlib import Path

from autogen_agentchat.messages import BaseChatMessage
from autogen_ext.models.replay import ReplayChatCompletionClient

from datapilot.agents import build_task, build_team

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "sample_data" / "sales_2026.csv"

BUGGY = '''```python
# filename: analysis.py
import pandas as pd
df = pd.read_csv("data.csv")
print(df.groupby("category")["revenue"].sum())
```'''

GOOD = '''Fixed: revenue column is now created before grouping.
```python
# filename: analysis.py
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
df = pd.read_csv("data.csv", parse_dates=["order_date"])
df["revenue"] = df["units"] * df["unit_price"] * (1 - df["discount"])
df["month"] = df["order_date"].dt.month
m = df[df["month"].isin([8, 9])].pivot_table(index="category", columns="month", values="revenue", aggfunc="sum")
m["drop"] = m[8] - m[9]
top = m["drop"].idxmax()
print(f"Biggest drop: {top} Aug {m.loc[top, 8]:.2f} Sep {m.loc[top, 9]:.2f}")
ax = m[[8, 9]].plot(kind="bar")
ax.set_title("Revenue by category, Aug vs Sep 2026"); ax.set_xlabel("Category"); ax.set_ylabel("Revenue (Rs)")
plt.savefig("category_trend.png", dpi=120, bbox_inches="tight"); plt.close()
print("Saved: category_trend.png")
```'''


def run(responses, work_dir, mode="smart"):
    shutil.rmtree(work_dir, ignore_errors=True)
    work_dir.mkdir(parents=True)
    shutil.copy(SAMPLE, work_dir / "data.csv")
    team, executor = build_team(ReplayChatCompletionClient(responses), work_dir, mode=mode)

    async def go():
        await executor.start()
        try:
            return await team.run(task=build_task("Which category dropped most in Sep vs Aug?", work_dir / "data.csv"))
        finally:
            await executor.stop()

    result = asyncio.run(go())
    return [m for m in result.messages if isinstance(m, BaseChatMessage)], result.stop_reason


def test_self_correction_and_approval(tmp_path):
    msgs, stop = run(
        [
            "1) revenue = units*unit_price*(1-discount) 2) group by month+category 3) biggest drop 4) chart",
            BUGGY,
            GOOD,
            "FEEDBACK: also print the percentage drop.",
            GOOD,
            "ANSWER\nElectronics dropped most.\n\nFILES\ncategory_trend.png | analysis.py\n\nAPPROVED",
        ],
        tmp_path / "run1",
    )
    speakers = [m.source for m in msgs]
    assert speakers == ["user", "planner", "coder", "executor", "coder", "executor",
                        "reviewer", "coder", "executor", "reviewer"]
    assert "KeyError" in msgs[3].to_text()               # real error from real execution
    assert "Biggest drop: Electronics" in msgs[5].to_text()  # fixed code ran
    assert "APPROVED" in stop or "Text" in stop
    assert (tmp_path / "run1" / "analysis.py").exists()
    assert (tmp_path / "run1" / "category_trend.png").exists()


def test_never_loops_forever(tmp_path):
    msgs, stop = run(["plan"] + [BUGGY] * 20, tmp_path / "run2")
    assert len(msgs) == 12
    assert "Maximum number of messages" in stop


def test_safety_block(tmp_path):
    bad = '```python\n# filename: analysis.py\nimport subprocess\nsubprocess.run(["ls", "/"])\n```'
    msgs, _ = run(["plan", bad, GOOD, "ANSWER\nx\nAPPROVED"], tmp_path / "run3")
    assert "not approved" in msgs[3].to_text().lower()


def test_round_robin_mode(tmp_path):
    msgs, stop = run(["plan", BUGGY, "FEEDBACK: KeyError, fix it.", "Coder: create revenue first.", GOOD,
                      "ANSWER\nElectronics.\nAPPROVED"], tmp_path / "run4", mode="roundrobin")
    assert [m.source for m in msgs] == ["user", "planner", "coder", "executor", "reviewer",
                                        "planner", "coder", "executor", "reviewer"]
    assert "APPROVED" in msgs[-1].to_text()


def test_rerun_gives_same_numbers(tmp_path):
    import subprocess, sys
    run(["plan", GOOD, "ANSWER\nx\nAPPROVED"], tmp_path / "run5")
    outs = [subprocess.run([sys.executable, "analysis.py"], cwd=tmp_path / "run5",
                           capture_output=True, text=True).stdout for _ in range(2)]
    assert outs[0] == outs[1] and "Biggest drop" in outs[0]


def test_answer_without_approved_word_still_stops(tmp_path):
    msgs, stop = run(["plan", GOOD, "ANSWER\nElectronics.\n\nSUGGESTED NEXT QUESTION\nDiscounts?"] + ["extra"] * 5,
                     tmp_path / "run6")
    assert msgs[-1].source == "reviewer" and len(msgs) == 5