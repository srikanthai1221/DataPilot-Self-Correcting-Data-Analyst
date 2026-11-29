# 📊 DataPilot: Self-Correcting Data Analyst

Ask a business question about your sales data in plain English. A team of AutoGen agents plans the analysis, writes Python, runs it in a sandbox, **fixes its own errors**, reviews the result, and returns a plain-English answer with charts and the working `analysis.py`.

> Social Eagle AI Academy · Track 3 Agentic AI · AutoGen

![screenshot]🎥 Demo video: [docs/DataPilot_demo_voiceover.mp4](docs/DataPilot_demo_voiceover.mp4)

## How it works

```
Ask ─▶ Planner ─▶ Coder ─▶ Executor ─┬─ error ──▶ back to Coder (no human needed)
                                      └─ OK ────▶ Reviewer ─┬─ FEEDBACK ─▶ back to Coder
                                                            └─ APPROVED ─▶ You approve or ask a follow-up
```

| Agent | Job |
|---|---|
| Planner | Reads the question and the data columns, writes a short step-by-step plan |
| Coder | Writes `analysis.py` (pandas + matplotlib); rewrites it when it gets an error |
| Executor | `CodeExecutorAgent` – runs the code in `sandbox/<session>/` (or Docker) and returns output or errors |
| Reviewer | Checks the answer, numbers and chart labels; replies `APPROVED` + final answer, or `FEEDBACK` |
| You (User Proxy) | Approve the answer, or ask a follow-up that continues the same session |

**Safety limits:** stops on `APPROVED` (from the Reviewer only) or after 12 messages. Code is checked by an approval function (no `subprocess`, `os.system`, file deletion, network) and runs only inside the sandbox folder or a Docker container.

**Team types (sidebar):** `RoundRobinGroupChat` (core brief) or `SelectorGroupChat` with a routing function (stretch goal) that sends errors straight back to the Coder.

## Tech stack
AutoGen AgentChat 0.7 (`AssistantAgent`, `CodeExecutorAgent`, `RoundRobinGroupChat`, `SelectorGroupChat`, `TextMentionTermination`, `MaxMessageTermination`, `UserProxyAgent`) · OpenAI · pandas · matplotlib · Streamlit

## Project structure
```
DataPilot/
├── app.py                  # Streamlit chat app
├── cli.py                  # Terminal version with UserProxyAgent
├── datapilot/
│   ├── agents.py           # Agents, prompts, safety check, team, termination
│   └── report.py           # PDF export (stretch goal)
├── make_sample_data.py     # Creates sample_data/sales_2026.csv (12,480 rows)
├── sample_data/sales_2026.csv
├── tests/test_loop_offline.py   # Proves the loop works without an API key
├── deploy/                 # systemd, nginx, Docker sandbox image
├── requirements.txt
└── .env.example
```

## Run it locally (10 minutes)
Requires Python 3.10+.
```bash
git clone https://github.com/srikanthai1221/DataPilot-Self-Correcting-Data-Analyst.git
cd DataPilot-Self-Correcting-Data-Analyst
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
python -m pip install -r requirements.txt
cp .env.example .env               # then put your OPENAI_API_KEY in .env
python -m pytest -q tests          # 5 passed = agent loop works (no API cost)
python -m streamlit run app.py
```
Open http://localhost:8501, upload `sample_data/sales_2026.csv` and ask the sample question.

## Sample input
```
order_date,region,category,product,units,unit_price,discount
2026-08-02,South,Electronics,Earbuds X2,14,1999,0.10
```
**Question:** Which category had the biggest revenue drop in September vs August, and which region caused most of it?

## Sample output
```
ANSWER
Electronics had the biggest drop: revenue fell from Rs X L in August to Rs Y L in September (down Z%).

WHERE IT CAME FROM
South region caused most of the drop; Earbuds X2 and Smartwatch Lite explain most of it.

FILES
category_trend.png | region_breakdown.png | analysis.py

SUGGESTED NEXT QUESTION
Did discounts on Earbuds X2 change between August and September?
```
_Replace this block with the real output from your own run._

## Done checklist
- [x] Agents fix a code error on their own (see the ERROR → Fixed step in the conversation; also `tests/`)
- [x] Code runs only inside `sandbox/` or Docker
- [x] Stops on APPROVED or after 12 messages
- [x] Re-running `analysis.py` gives the same numbers (button in the app)
- [x] Every chart has a title, axis labels and units (enforced by Coder + Reviewer prompts)
- [x] Human approval works; follow-up questions continue the same session

## Stretch goals done
SelectorGroupChat routing · Excel files with multiple sheets · PDF report export
