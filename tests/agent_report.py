"""What happened inside an agent build, from the ledger and the gate files (no guessing).

    python tests/agent_report.py /tmp/e2e-real test
"""
import glob
import json
import sys


def main(workdir: str, run: str) -> None:
    for line in open(f"{workdir}/ledger/{run}.jsonl"):
        e = json.loads(line)
        if e.get("stage", "").startswith(("agent", "model")):
            keep = {k: v for k, v in e.items() if k not in ("at", "run_id") and v not in (None, "", [])}
            print(json.dumps(keep)[:300])
    for f in sorted(glob.glob(f"{workdir}/gates/{run}-cases-round*.json")):
        v = json.load(open(f))
        print(f"\n{f.split('/')[-1]}: {v['verdict']} {v['passed']}/{v['total']} {v.get('error', '')}")
        for r in v.get("results", []):
            if not r["ok"]:
                print(f"  FAIL {r['name']} (rule {r.get('rule')}): {str(r['why'])[:200]}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
