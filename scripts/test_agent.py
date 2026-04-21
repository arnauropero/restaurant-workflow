"""
Run the agent loop locally against the real Claude API.
No DB, no Twilio required.

Usage:
    python scripts/test_agent.py
"""
import asyncio
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from dotenv import load_dotenv
load_dotenv()

from app.agent import loop as agent
from app.agent.types import AgentContext
from app.llm.prompts import build_system_prompt


async def fake_tool(tool_name: str, tool_input: dict) -> str:
    """Stub tool executor — returns fake data so you can test without a DB."""
    print(f"  [tool called] {tool_name}({tool_input})")
    match tool_name:
        case "get_menu":
            return "STARTERS\n  • Bruschetta — €7.50\nMAINS\n  • Pasta Carbonara — €14.00\nDESSERTS\n  • Tiramisu — €6.00"
        case "check_availability":
            return f"Yes, we have availability on {tool_input.get('date')} at {tool_input.get('time')}."
        case "create_reservation":
            return f"Reservation confirmed! Ref: ABC12345. {tool_input.get('customer_name')}, {tool_input.get('party_size')} guest(s) on {tool_input.get('date')} at {tool_input.get('time')}."
        case _:
            return f"Tool '{tool_name}' not implemented in stub."


async def chat():
    history = []
    system_prompt = build_system_prompt("La Trattoria", "")
    print("=== Restaurant AI — local test ===")
    print("Type your message, or 'quit' to exit.\n")

    while True:
        user_input = input("You: ").strip()
        if user_input.lower() in ("quit", "exit", "q"):
            break
        if not user_input:
            continue

        history.append({"role": "user", "content": user_input})

        ctx = AgentContext(
            system_prompt=system_prompt,
            history=history,
            tool_executor=fake_tool,
            max_iterations=5,
            timeout_seconds=30.0,
        )

        print("  [thinking...]")
        run = await agent.run(ctx)

        print(f"Assistant: {run.reply}")
        if run.tool_calls:
            print(f"  [tools used: {', '.join(tc.name for tc in run.tool_calls)}]")
        print()

        history.append({"role": "assistant", "content": run.reply})


if __name__ == "__main__":
    asyncio.run(chat())
