"""Offline identity-matching tests; no network access required."""
import importlib.util
from pathlib import Path
import unittest

SPEC = importlib.util.spec_from_file_location("audit", Path(__file__).parents[1]/"audit_academic_indexes.py")
audit = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(audit)

class IdentityTests(unittest.TestCase):
    def setUp(self):
        self.record={"title":"A model of cyber–physical security", "author":[{"literal":"Ahmad Mohsin"},{"literal":"Jane Example"}]}

    def test_doi_normalization(self):
        self.assertEqual(audit.doi_norm("https://doi.org/10.1000/ABC"),"10.1000/abc")

    def test_punctuation_title_variation(self):
        self.assertTrue(audit.same_title(self.record,"A model of cyber-physical security"))

    def test_openalex_title_with_wrong_author_rejected(self):
        x={"title":self.record["title"],"authorships":[{"author":{"display_name":"Wrong Person"}}]}
        self.assertIsNone(audit.pick_oa(self.record,[x]))

    def test_openalex_same_title_author_matches(self):
        x={"title":self.record["title"],"authorships":[{"author":{"display_name":"Ahmad Mohsin"}}]}
        self.assertEqual(audit.pick_oa(self.record,[x]),x)

    def test_openalex_doi_title_disagreement_requires_manual_review(self):
        r={**self.record,"DOI":"10.1000/a"}
        x={"doi":"https://doi.org/10.1000/a","title":"Other topic","authorships":[{"author":{"display_name":"Ahmad Mohsin"}}]}
        self.assertEqual(audit.pick_oa(r,[x]),x)
        self.assertEqual(audit.result({"status":"response","source":"https://api.openalex.org"},r,x,audit.oa_info,"identifier")["status"],"review_required")

    def test_s2_arxiv_identifier(self):
        r={**self.record,"URL":"https://arxiv.org/abs/2601.12345v2"}
        x={"paperId":"A","title":r["title"],"externalIds":{"ArXiv":"2601.12345"},"authors":[{"name":"Ahmad Mohsin"}]}
        self.assertEqual(audit.pick_ss(r,[x]),x)

    def test_s2_conflicting_doi_rejected(self):
        r={**self.record,"DOI":"10.1000/a"}
        x={"paperId":"A","title":r["title"],"externalIds":{"DOI":"10.1000/other"},"authors":[{"name":"Ahmad Mohsin"}]}
        self.assertIsNone(audit.pick_ss(r,[x]))

    def test_s2_title_only_without_conflict(self):
        r={**self.record,"DOI":"10.1000/a"}
        x={"paperId":"A","title":r["title"],"externalIds":{},"authors":[{"name":"Ahmad Mohsin"}]}
        self.assertEqual(audit.pick_ss(r,[x]),x)

    def test_error_remains_failed(self):
        response={"status":"request_failed","source":"https://api.openalex.org","http_status":429}
        self.assertEqual(audit.result(response,self.record,None,audit.oa_info,"identifier")["status"],"request_failed")

if __name__ == "__main__":
    unittest.main()
