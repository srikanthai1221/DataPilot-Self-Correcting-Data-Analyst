# DataPilot: step-by-step build and deploy guide

Each step says **where** you do it. Commands are for zsh on your Intel MacBook Air and for the Hostinger VPS (Ubuntu).

Plan for the 3 days:
- **Day 1:** Phases 1–3. Set up, understand the code, and get the first local run working.
- **Day 2:** Phases 4–5. Test with your own data, record the evidence, and push to GitHub.
- **Day 3:** Phases 6–8. Deploy to the VPS, do the optional Docker sandbox, then submit.

---

## Phase 1: Set up on your Mac

**1.1 Check your Python version.** *Where: Mac Terminal*
```bash
python3 --version
```
You need 3.10 or newer, because AutoGen 0.7 doesn't run on older versions. If yours is older, run `brew install python@3.12` and use `python3.12` in place of `python3` in step 1.3.

**1.2 Unzip the project.** *Where: Finder*
Unzip `DataPilot.zip` into your projects folder, then open the `DataPilot` folder in VS Code (**File → Open Folder**).

**1.3 Create and activate a virtual environment.** *Where: VS Code terminal (Terminal → New Terminal), inside the DataPilot folder*
```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```
You should see `(.venv)` at the start of the prompt. Always install with `python -m pip`, never plain `pip`.
Then pick the venv as the interpreter. *Where: VS Code Command Palette (Cmd+Shift+P)* → "Python: Select Interpreter" → `./.venv/bin/python`.

**1.4 Add your API key.** *Where: VS Code terminal, then VS Code editor*
```bash
cp .env.example .env
```
Open `.env` and set `OPENAI_API_KEY=sk-...`. Keep `OPENAI_MODEL=gpt-4o-mini`, which is cheap and good enough. Don't change `.gitignore`: it keeps `.env` out of GitHub.

**1.5 Prove the agent loop works, with no API cost.** *Where: VS Code terminal*
```bash
python -m pytest -q tests
```
You should get `5 passed`. These tests use a scripted fake LLM, but the code really runs. They prove five things:
- The Executor returns a real `KeyError`.
- The Coder's fix runs.
- The Reviewer can send work back.
- The run stops on APPROVED, or at 12 messages.
- Re-running `analysis.py` gives the same numbers.

---

## Phase 2: Understand what you are submitting

Read these files in the VS Code editor. You'll be asked to explain them in the demo.

| File | What to look at |
|---|---|
| `datapilot/agents.py` | `PLANNER_PROMPT`, `CODER_PROMPT` and `REVIEWER_PROMPT`: one job for each agent |
| `datapilot/agents.py` → `safety_check` | Blocks `subprocess`, `os.system`, file deletion and network calls before any code runs |
| `datapilot/agents.py` → `make_code_executor` | Runs code in the local `sandbox/<session>/` folder, or in Docker when `USE_DOCKER=true` |
| `datapilot/agents.py` → `smart_selector` | The agentic routing: error → Coder, OK → Reviewer, feedback → Coder |
| `datapilot/agents.py` → `build_team` | `TextMentionTermination("APPROVED", sources=["reviewer"]) \| MaxMessageTermination(12)` |
| `app.py` | Streamlit chat, live agent messages, answer, charts, downloads, re-run check, Approve button, follow-ups |
| `cli.py` | The same team in the terminal, using AutoGen's `UserProxyAgent` for the human approval step |

There are two team types, and you choose between them in the sidebar:
- **Round robin** is the core brief (`RoundRobinGroupChat`). It has a fixed speaking order, so after an error the Reviewer and the Planner each speak once before the Coder gets another turn.
- **Smart routing** is the stretch goal (`SelectorGroupChat` with a routing function). Errors go straight back to the Coder, which uses fewer messages.

---

## Phase 3: First real run

**3.1 Start the app.** *Where: VS Code terminal (venv active)*
```bash
python -m streamlit run app.py
```
**3.2 Run the sample question.** *Where: browser at http://localhost:8501*
1. Upload `sample_data/sales_2026.csv`. It has 12,480 rows. Electronics in the South has a built-in September drop.
2. Ask: *Which category had the biggest revenue drop in September vs August, and which region caused most of it?*
3. Watch the agents. You should see Planner → Coder → Executor → (ERROR → Coder "Fixed:") → Reviewer (FEEDBACK or APPROVED).
4. Check the answer box, the charts, and the downloads (analysis.py, PNGs, PDF).
5. Click **Re-run analysis.py and compare numbers**. It should say *Same numbers ✅*.
6. Click **Approve answer**, then type a follow-up such as *Did discounts on Earbuds X2 change between August and September?* The same session continues.

**3.3 If the first run has no error to fix.** A good model often writes correct code the first time. You need one run that shows ERROR → Fixed, because it's checklist item 1. To get one, ask something that tempts a mistake. Example: *Show revenue by month for each region, and the month-on-month growth %.* The column `revenue` and `month` don't exist yet, so this often produces a KeyError or a date-parsing error. Run 2–3 questions until you have a clear ERROR → Fixed run, and take screenshots.

**3.4 Optional: try the terminal version.** *Where: VS Code terminal*
```bash
python cli.py sample_data/sales_2026.csv
```
This is the `UserProxyAgent` step. Type `approve`, or type a follow-up.

**Common problems**
- `ModuleNotFoundError`: the venv isn't active. Run `source .venv/bin/activate`, then reinstall with `python -m pip install -r requirements.txt`.
- `OPENAI_API_KEY missing` in the sidebar: `.env` isn't in the project folder, or the key line has spaces or quotes.
- `401` or `insufficient_quota`: check your key and billing on platform.openai.com.
- The run stops at 12 messages without APPROVED. This is expected behaviour (the safety limit). Type a follow-up such as *continue and fix the last error*.

---

## Phase 4: Test with your own data (required by the brief)

*Where: browser (app) + Excel/Numbers*
1. Make or download a second sales file with different columns, for example `date, store, item, qty, price`. Save one copy as an Excel file with **2 sheets**. This tests the multi-sheet stretch goal: a sheet picker appears.
2. Ask 3 different questions, such as top products, monthly trend, or which store underperforms.
3. For each chart, confirm it has a title, axis labels and units (checklist item 5).

---

## Phase 5: Evidence and GitHub

**5.1 Take screenshots.** *Where: browser, Cmd+Shift+4*
- The agent conversation showing **ERROR → Fixed**
- The final answer with the charts
- The "Same numbers ✅" check

Make a folder `docs/` in the project and save the main screenshot as `docs/screenshot.png`. The README already links to it.

**5.2 Update the README.** *Where: VS Code editor*
In the **Sample output** section, replace the placeholder with your real answer text. Change `<your-username>` to `srikanthai1221`.

**5.3 Create the repository.** *Where: browser, github.com → New repository*
Name it `DataPilot-Self-Correcting-Data-Analyst`, make it Public, and **don't** add a README or .gitignore (the project already has both).

**5.4 Push the code.** *Where: VS Code terminal*
```bash
git init
git add .
git status            # check that .env and .venv are NOT listed
git commit -m "DataPilot: self-correcting data analyst with AutoGen"
git branch -M main
git remote add origin https://github.com/srikanthai1221/DataPilot-Self-Correcting-Data-Analyst.git
git push -u origin main
```

---

## Phase 6: Deploy to your Hostinger VPS at datapilot.srikanthjayaram.com

**6.1 Point the subdomain at the VPS.** *Where: browser, Hostinger hPanel → Domains → srikanthjayaram.com → DNS / Nameservers*
Add an **A record**: Name `datapilot`, Points to `<your VPS IP>`, TTL default. It can take 5–30 minutes to work.

**6.2 Open the VPS terminal.** *Where: Safari → Hostinger hPanel → VPS → Browser terminal*

**6.3 Install the system packages.** *Where: VPS terminal*
```bash
apt update
apt install -y python3-venv python3-pip git nginx certbot python3-certbot-nginx
python3 --version          # must be 3.10+
```

**6.4 Get the code and install it.** *Where: VPS terminal*
```bash
cd /opt
git clone https://github.com/srikanthai1221/DataPilot-Self-Correcting-Data-Analyst.git DataPilot
cd /opt/DataPilot
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pytest -q tests          # 5 passed
```

**6.5 Create the .env file on the server.** *Where: VPS terminal*
```bash
cp .env.example .env
nano .env
```
Paste your key, then set `APP_PASSWORD=<an access code>`. Anyone using the online app then has to enter that code, so strangers can't spend your OpenAI credit. Save with Ctrl+O, Enter, then Ctrl+X. Also set a monthly budget limit in the OpenAI dashboard.

**6.6 Pick a free port.** *Where: VPS terminal*
```bash
ss -tlnp | grep 850
```
Your other Streamlit apps already use some 850x ports. If 8505 is taken, change `8505` to a free port in both `deploy/datapilot.service` and `deploy/nginx-datapilot.conf`.

**6.7 Run the app as a service, so it restarts on reboot.** *Where: VPS terminal*
```bash
cp deploy/datapilot.service /etc/systemd/system/datapilot.service
systemctl daemon-reload
systemctl enable --now datapilot
systemctl status datapilot         # should show "active (running)"
```

**6.8 Set up nginx and HTTPS.** *Where: VPS terminal*
```bash
cp deploy/nginx-datapilot.conf /etc/nginx/sites-available/datapilot
ln -s /etc/nginx/sites-available/datapilot /etc/nginx/sites-enabled/
nginx -t && systemctl reload nginx
certbot --nginx -d datapilot.srikanthjayaram.com
```

**6.9 Test the live app.** *Where: browser*
Open https://datapilot.srikanthjayaram.com, enter the access code, and repeat the Phase 3 test.

**6.10 Update the server later.** *Where: VPS terminal*
```bash
cd /opt/DataPilot && git pull && source .venv/bin/activate && python -m pip install -r requirements.txt && systemctl restart datapilot
```
To see errors, run `journalctl -u datapilot -n 50 --no-pager`.

---

## Phase 7 (recommended on the VPS): Docker sandbox

The local folder sandbox is fine for the brief, but on a public server Docker gives stronger isolation.
*Where: VPS terminal*
```bash
curl -fsSL https://get.docker.com | sh
cd /opt/DataPilot
docker build -t datapilot-sandbox -f deploy/Dockerfile.sandbox deploy/
source .venv/bin/activate && python -m pip install "autogen-ext[docker]>=0.7.5,<0.8"
nano .env              # set USE_DOCKER=true
systemctl restart datapilot
```
The sidebar should now say **Code runs in: Docker container**. Run one question to confirm it works. If it fails, set `USE_DOCKER=false` again and check `journalctl -u datapilot`.

---

## Phase 8: Submit

Go through the done checklist and tick every item.

| Checklist item | How you prove it |
|---|---|
| Agents fix an error on their own | Screenshot or video of ERROR → Fixed |
| Code runs only in the sandbox or Docker | Sidebar shows `sandbox/<id>/` or Docker; `safety_check` blocks dangerous code |
| Stops on APPROVED or after 12 messages | Stop reason is shown under the chat; `tests/` cover both cases |
| Re-run gives the same numbers | The "Same numbers ✅" button |
| Charts have a title, labels and units | Show the charts |
| Human approval works, and follow-ups continue the session | Approve button, plus a follow-up in the same chat |

Then submit:
1. **GitHub link.** Share it in the WhatsApp group. *Where: WhatsApp*
2. **Demo video (2–3 minutes).** *Where: Mac, Cmd+Shift+5 → Record Selected Portion*
   - Upload the data and ask a question.
   - Show the agent conversation with ERROR → Fixed and the Reviewer feedback.
   - Show the answer, the charts and the downloads.
   - Show the re-run check.
   - Approve, then ask a follow-up.
   - Show the live URL.
3. Post the video in the community. It can also be your LinkedIn post.

Final self-check: could someone who has never seen the project run it in 10 minutes using only the README?
