"""Rebuild a product offline from an earlier run's real brief, answers and tool list, with the real models.
No Sim Hours attempt is used and nothing is deployed or sent: discovery is not repeated, hidden cases run locally.

    SIMHOURS_WORKDIR=/tmp/rehearse MODEL_PROVIDER=claude-cli MODEL_LARGE=opus MODEL_SMALL=sonnet \\
        python tests/rehearse_build.py runs/orders-work/<order folder> conversations/<product>/<order>.jsonl
"""
import asyncio
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from harness import agent_build, factory, pipeline  # noqa: E402


async def main(order_dir: str, conversation_file: str) -> None:
    started = time.time()
    view = json.load(open(os.path.join(order_dir, "view.json")))
    tools, docs = agent_build.service_tools(json.load(open(os.path.join(order_dir, "tools-factory.json"))))
    agent_build.TOOL_DOCS.update(docs)
    talk = [json.loads(line) for line in open(conversation_file)]
    talk = [{**c, "answer": agent_build.answer_text(c.get("answer"))} for c in talk]
    people = pipeline.find_people(view)
    questions = [] if os.environ.get("SKIP_QUESTIONS") else await agent_build.followup_questions("rehearsal", pipeline.brief_text(view), people, [], 50)
    print(f"QUESTIONS {len(questions)}, longest {max((len(q['question'].split()) for q in questions), default=0)} words")
    for q in questions:
        print("  ", q["persona_id"], "|", q["question"], flush=True)
    work = os.path.join(factory.WORKDIR, "product")
    result = await agent_build.build("rehearsal", work, pipeline.brief_text(view), people, talk, tools)
    print("APPROVAL RULES", json.dumps(result["spec"]["policy"].get("approval_rules"), ensure_ascii=False, indent=1))
    v = result["verdict"]
    print("RESULT ok:", result["ok"], "partial:", bool(result.get("partial")), "rounds:", result["rounds"],
          f"cases: {v.get('passed')}/{v.get('total')}", "safety failed:", v.get("safety_failed"), f"{time.time() - started:.0f} s")
    for r in v.get("results", []):
        if not r["ok"]:
            print("  FAILED", r["name"], "|", r["why"][:300])

asyncio.run(main(*sys.argv[1:3]))
