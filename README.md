# 📊 DataPilot: Self-Correcting Data Analyst

Ask a business question about your sales data in plain English. A team of AutoGen agents plans the analysis, writes Python, runs it in a sandbox, **fixes its own errors**, reviews the result, and returns a plain-English answer with charts and the working `analysis.py`.

> Social Eagle AI Academy · Track 3 Agentic AI · AutoGen

![DataPilot answer and charts](docs/Screenshot%201%20for%20approved%20results.png)

🎥 **Demo video (80 s, with voice-over):** [docs/DataPilot_demo.mp4](docs/DataPilot_demo.mp4)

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

## Sample output (real run on `sample_data/sales_2026.csv`)
```
ANSWER
The category with the largest revenue drop is Electronics, and the region responsible
for most of it is South, with a drop amount of Rs 1662350.65 (16.62 Lakh).

WHERE IT CAME FROM
South caused 73.1% of the Electronics drop (North 14.8%, East 12.1%).

FILES
revenue_drops_by_category.png | regional_contribution_to_drop.png | analysis.py

SUGGESTED NEXT QUESTION
What were the revenue changes for each category in September compared to August?
```

Agent conversation for this run (shortened): Planner → Coder → Executor **ERROR** (`ValueError: Wedge sizes 'x' must be non negative` in the pie chart) → Coder **Fixed** → Executor OK → Reviewer **APPROVED** → human approved in the app.

![Approved result](docs/Screenshot%202%20for%20approved%20results.png)

## Done checklist
- [x] Agents fix a code error on their own (see the ERROR → Fixed step in the conversation; also `tests/`)
- [x] Code runs only inside `sandbox/` or Docker
- [x] Stops on APPROVED or after 12 messages
- [x] Re-running `analysis.py` gives the same numbers (button in the app)
- [x] Every chart has a title, axis labels and units (enforced by Coder + Reviewer prompts)
- [x] Human approval works; follow-up questions continue the same session

## Stretch goals done
SelectorGroupChat routing · Excel files with multiple sheets · PDF report export
