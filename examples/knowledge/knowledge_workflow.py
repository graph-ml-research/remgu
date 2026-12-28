"""Create one research idea and turn it into a testable hypothesis.

Run from the repository root:
    python examples/knowledge/knowledge_workflow.py

The records are private and saved under .research/knowledge/.
"""
from remgu import HypothesisManager, IdeaManager, KnowledgeStore

store = KnowledgeStore()
store.initialize()

idea_id = IdeaManager(store).create(
    "Compare random-walk ordering with degree-based ordering on the same graph.",
    visibility="private",
)
hypothesis_id = HypothesisManager(store).create_from_idea(
    idea_id,
    "Random-walk ordering improves validation robustness.",
    visibility="private",
)

print(f"Created idea: {idea_id}")
print(f"Created hypothesis: {hypothesis_id}")
