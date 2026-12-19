"""Larkspur run 6: five rounds swung between two versions, each breaking what the other had right."""
import asyncio

from harness import agent_build


def verdict(tmp_path, n, failed):
    names = ["before", "after", "c", "d"]
    f = tmp_path / f"x-cases-round{n}.json"
    f.write_text("{}")
    return {"verdict": "fail" if failed else "pass", "passed": 4 - len(failed), "total": 4, "safety_failed": failed, "file": str(f),
            "results": [{"name": x, "rule": "R2", "ok": x not in failed, "why": f"{x} is wrong"} for x in names]}


def test_the_builder_starts_from_its_best_version_and_hears_what_the_others_broke(monkeypatch, tmp_path):
    (tmp_path / "desk").mkdir()
    answers = {1: ["after"], 2: ["before", "c"], 3: []}
    got = []

    async def implement(run_id, spec, tools, feedback, round_no, shapes, last_code):
        got.append((feedback, last_code))
        return f"VERSION = {round_no}"
    monkeypatch.setattr(agent_build, "implement", implement)
    monkeypatch.setattr(agent_build, "evaluate", lambda run, d, c, n: verdict(tmp_path, n, answers[n]))
    monkeypatch.setattr(agent_build, "MAX_ROUNDS", 3)
    result = asyncio.run(agent_build.implement_loop("r", str(tmp_path), {}, {}, "none.json"))
    assert result["ok"] and result["rounds"] == 3
    assert got[1][1] == got[2][1] == "VERSION = 1"          # round 2 was weaker, so round 3 starts from round 1
    assert "after is wrong" in got[2][0].split("YOUR VERSION ABOVE")[0]
    assert "before is wrong" in got[2][0].split("YOUR VERSION ABOVE")[1]
    assert (tmp_path / "x-code-round2.py").read_text() == "VERSION = 2"
