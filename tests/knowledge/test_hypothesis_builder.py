import unittest
from remgu import MultiMaterialHypothesisBuilder


class TestMultiMaterialHypothesisBuilder(unittest.TestCase):
    def test_links_multiple_material_types(self):
        proposal=MultiMaterialHypothesisBuilder().build('H',[
            {'id':'p1','type':'paper'},{'id':'n1','type':'note'}],reasoning='Combined evidence')
        self.assertEqual(len(proposal['sources']),2)
        self.assertEqual(proposal['review_status'],'pending_review')

    def test_persists_into_proposal_review_lifecycle(self):
        import tempfile
        from remgu import KnowledgeStore, ProposalManager
        with tempfile.TemporaryDirectory() as tmp:
            builder = MultiMaterialHypothesisBuilder()
            proposal = builder.build('A testable hypothesis', [{'id': 'paper-a', 'type': 'paper'}],
                                     reasoning='Evidence suggests a relationship')
            manager = ProposalManager(KnowledgeStore(tmp))
            proposal_id = builder.persist(proposal, manager)
            manager.review(proposal_id, 'accept', reviewer='student')
            entity_id = proposal['id']
            saved = KnowledgeStore(tmp).get('hypothesis', entity_id)
            self.assertEqual(saved['text'], 'A testable hypothesis')
            self.assertEqual(saved['provenance']['review_status'], 'accepted')
