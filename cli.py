"""
DataPilot in the terminal, with AutoGen's UserProxyAgent as the human approval step.

Run:  python cli.py sample_data/sales_2026.csv
"""

import asyncio
import os
import shutil
import sys
from pathlib import Path

from autogen_agentchat.agents import UserProxyAgent
from autogen_agentchat.messages import TextMessage
from autogen_agentchat.ui import Console
from autogen_core import CancellationToken
from autogen_ext.models.openai import OpenAIChatCompletionClient
from dotenv import load_dotenv

from datapilot.agents import build_task, build_team

load_dotenv()


async def main(csv_file: str):
    work_dir = Path("sandbox") / "cli"
    work_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy(csv_file, work_dir / "data.csv")

    client = OpenAIChatCompletionClient(model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"))
    team, executor = build_team(client, work_dir, mode="smart")
    user_proxy = UserProxyAgent("user_proxy", input_func=input)  # the human

    question = input("Your question: ")
    task = build_task(question, work_dir / "data.csv")
    await executor.start()
    try:
        while True:
            await Console(team.run_stream(task=task))
            # Human-in-the-loop: approve, or type a follow-up (same session continues)
            prompt = TextMessage(content="Type 'approve' to accept, or ask a follow-up question:", source="system")
            print("\n" + prompt.content)
            reply = await user_proxy.on_messages([prompt], CancellationToken())
            answer = reply.chat_message.to_text().strip()
            if answer.lower() in ("approve", "approved", "yes", "ok", ""):
                print(f"Approved. Files are in {work_dir}/")
                break
            task = f"Follow-up question from the user: {answer}\n(Same data.csv. Update analysis.py to answer it.)"
    finally:
        await executor.stop()
        await client.close()


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "sample_data/sales_2026.csv"))
