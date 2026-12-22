import pytest

from jobflow.llm import AgentError
from jobflow.models import Job, Profile


class ScriptedLLM:
    """Answers each agent from a queue; an exception in the queue is raised."""

    def __init__(self, **answers):
        self.answers = {name: list(items) for name, items in answers.items()}
        self.calls = []

    def complete(self, agent, system, user, schema, key):
        self.calls.append(agent)
        queue = self.answers.get(agent)
        if not queue:
            raise AgentError(f"no scripted answer for {agent}")
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


@pytest.fixture
def job():
    return Job("j1", "Junior AI Engineer", "Example Robotics", "jobs@example.com", "Python, LLMs.")


@pytest.fixture
def profile():
    return Profile("Alex Example", {"f1": "Built 2 LLM tools in Python.", "f2": "Studies CS."})


@pytest.fixture
def good():
    return {
        "score": {"score": 85, "reason": "Python match."},
        "draft": {
            "headline": "Junior AI Engineer",
            "bullets": [{"text": "Built 2 LLM tools in Python.", "fact_ids": ["f1"]}],
            "cover_note": "I would like to apply.",
        },
        "approve": {"verdict": "approve", "feedback": ""},
        "revise": {"verdict": "revise", "feedback": "Be more specific."},
    }
