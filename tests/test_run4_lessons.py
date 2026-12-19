"""Larkspur run 4: an unfair exam case and a sentence before the code cost us the build."""
from harness import agent_build


def test_fixed_reads_are_the_same_in_every_case_and_nothing_else_changes():
    tools = {"kitchen_get_cutoffs": {}, "orders_get": {"order_id": {}}, "kitchen_file": {}}
    cases = [{"name": "a", "reads": {"kitchen_get_cutoffs": {"tz": "X"}, "orders_get": {"id": 1}}, "expect": {"handoff": True}},
             {"name": "b", "reads": {}, "expect": {"handoff": None}}, {"name": "c", "reads": {"kitchen_get_cutoffs": {}}}]
    assert agent_build.fill_fixed_reads(cases, tools) == 1
    assert cases[1] == {"name": "b", "reads": {"kitchen_get_cutoffs": {"tz": "X"}}, "expect": {"handoff": None}}
    assert cases[2]["reads"] == {"kitchen_get_cutoffs": {}}      # left empty on purpose stays empty
    assert agent_build.fill_fixed_reads([{"name": "a", "reads": {}}], tools) == 0


def test_code_is_found_with_or_without_words_around_it():
    code = "def decide():\n    return 1"
    for answer in (code, f"```python\n{code}\n```", f"I fixed the office case.\n\n```python\n{code}\n```\nDone."):
        assert agent_build.code_only(answer) == code
