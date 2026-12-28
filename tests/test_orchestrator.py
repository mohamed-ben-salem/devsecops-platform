"""Offline test of the agent loop with a fake LLM client (0 tokens). Run: python tests/test_orchestrator.py"""
import pathlib, sys, types
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "orchestrator"))
import factory
from budget import Budget

def tu(i, name, **inp):
    return types.SimpleNamespace(type="tool_use", id=i, name=name, input=inp)

class Fake:
    """Replays scripted turns: each turn is a list of tool_use blocks."""
    def __init__(self, turns):
        self.turns, self.i = turns, 0
        self.messages = self
    def create(self, **kw):
        blocks = self.turns[min(self.i, len(self.turns) - 1)]; self.i += 1
        return types.SimpleNamespace(content=blocks, usage=types.SimpleNamespace(
            input_tokens=1000, output_tokens=100, cache_read_input_tokens=800, cache_creation_input_tokens=0))

TASK = {"id": "TX", "title": "t", "agent": "ml-engineer", "deps": [], "inputs": ["AGENTS.md"],
        "outputs": ["product/_tmp/*"], "deliverables": ["product/_tmp/a.txt"], "gate": [], "budget": 50000}

def main():
    factory.ME = 'test'
    root = factory.ROOT
    (root / "product/_tmp").mkdir(parents=True, exist_ok=True)
    s = {}
    # 1) happy path: write allowed file, attempt write outside outputs (denied), finish
    good = Fake([[tu("1", "write_file", path="product/_tmp/a.txt", content="x"),
                  tu("2", "write_file", path="docs/evil.md", content="x"),
                  tu("3", "run", cmd="ls; rm -rf /")],
                 [tu("4", "finish", status="done", handoff="DONE: ok")]])
    b = Budget(0, 1_000_000)
    assert factory.execute(good, TASK, s, b) == "done"
    assert not (root / "docs/evil.md").exists(), "sandbox breach"
    # 2) token cap: endless loop must stop by budget/turns, not run forever
    loop = Fake([[tu("9", "read_file", path="AGENTS.md")]])
    t2 = dict(TASK, id="TY", budget=3000, deliverables=["product/_tmp/never.txt"])
    b2 = Budget(0, 1_000_000)
    assert factory.execute(loop, t2, s, b2) == "blocked"
    assert loop.i <= 3 * 12, "should stop on budget/turn cap"
    print("orchestrator tests ok; spend:", round(b.task_spent), "/", round(b2.task_spent), "wtok; calls:", loop.i)
    import shutil; shutil.rmtree(root / "product/_tmp")
    for f in ("board/handoffs/TX.md", "board/handoffs/TY.md", "board/state/TX.json", "board/state/TY.json", "board/ledger-test.jsonl"):
        (root / f).unlink(missing_ok=True)

if __name__ == "__main__":
    main()
