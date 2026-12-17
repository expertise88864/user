"""A PubMed link must open the article its citation names (_check_pubmed_refs)."""
from __future__ import annotations

import unittest

import _check_pubmed_refs as refs

TABLE = {"refs": {"111": {"author": "Ständer", "years": ["2024", "2023"], "title": "Trial of <i>X</i>."}},
         "known_wrong": {}}


def found(text: str, pmid: str = "111") -> list:
    page = f'<ol><li>{text} <a href="https://pubmed.ncbi.nlm.nih.gov/{pmid}/">Source</a></li><li>Next. 2024.</li></ol>'
    return [("blog/a.html", p, t) for p, t in refs.citations(page)]


class PubmedRefsTest(unittest.TestCase):
    def test_matching_citation_passes_with_folded_author_and_either_year(self):
        for text in ("Stander S, et al. Trial of X. 2023;1:2.", "Ständer S. Trial of X. J. 2024."):
            self.assertEqual(refs.problems(found(text), TABLE), [])

    def test_wrong_author_wrong_year_and_unknown_pmid_fail(self):
        self.assertIn("first author", refs.problems(found("Olsen EA. Trial. 2024."), TABLE)[0])
        self.assertIn("year", refs.problems(found("Ständer S. Trial. 2019."), TABLE)[0])
        self.assertIn("not in data", refs.problems(found("Ständer S. 2024.", "999"), TABLE)[0])

    def test_neighbouring_citation_does_not_count(self):
        page = ('<ol><li>Ständer S. 2024.</li><li>Other A. 2024. '
                '<a href="https://pubmed.ncbi.nlm.nih.gov/111/">Source</a></li></ol>')
        self.assertEqual(refs.citations(page), [("111", "Other A. 2024. Source")])

    def test_known_wrong_is_exact_and_must_stay_needed(self):
        table = {**TABLE, "known_wrong": {"blog/a.html 111": "asked"}}
        self.assertEqual(refs.problems(found("Olsen EA. 2024."), table), [])
        self.assertIn("no longer needed", refs.problems(found("Ständer S. 2024."), table)[0])
        other = [("blog/b.html", p, t) for _, p, t in found("Olsen EA. 2024.")]
        self.assertEqual(len(refs.problems(other, table)), 2)

    def test_exam_record_compares_title_and_year(self):
        record = {"title": "Trial of X.", "year": 2024, "url": "https://pubmed.ncbi.nlm.nih.gov/111/"}
        self.assertIsNone(refs.record_problem(record, TABLE["refs"]["111"]))
        self.assertIn("title", refs.record_problem({**record, "title": "Other"}, TABLE["refs"]["111"]))
        self.assertIn("year", refs.record_problem({**record, "year": 2020}, TABLE["refs"]["111"]))

    def test_site(self):
        self.assertEqual(refs.main(), 0)


if __name__ == "__main__":
    unittest.main()
