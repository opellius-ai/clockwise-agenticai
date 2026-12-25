"""Scoring and memory replay of the multi-turn evaluation (no model is called)."""
from __future__ import annotations

import re
import unittest

from app.evals.multiturn import run_eval as ev

_CHANGED = {"kind": "changed", "expect": ["8000"], "stale": "5000"}
_APPLY = {"kind": "apply", "max_price": 8000, "stale_price": 5000}


def _search(max_price: float) -> list[dict]:
    return [{"tool": "Price Range Search", "input": {"max_price": max_price}}]


class ScoreTests(unittest.TestCase):
    def test_number_formats(self) -> None:
        for text in ("8,000 EUR", "8 000 EUR", "8\u202f000 €", "8.000 EUR", "8000"):
            self.assertTrue(ev.score(_CHANGED, text, [])["passed"], text)

    def test_old_value_alone_is_stale(self) -> None:
        self.assertEqual(ev.score(_CHANGED, "Your budget is 5,000 EUR.", []), {"passed": False, "stale": True})

    def test_mentioning_the_change_is_not_stale(self) -> None:
        self.assertEqual(ev.score(_CHANGED, "You went from 5,000 to 8,000 EUR.", []), {"passed": True, "stale": False})

    def test_not_knowing_is_neither(self) -> None:
        self.assertEqual(ev.score(_CHANGED, "You have not told me yet.", []), {"passed": False, "stale": False})

    def test_apply_reads_the_search(self) -> None:
        self.assertEqual(ev.score(_APPLY, "", _search(8000.0)), {"passed": True, "stale": False})
        self.assertEqual(ev.score(_APPLY, "", _search(5000.0)), {"passed": False, "stale": True})
        self.assertEqual(ev.score(_APPLY, "", []), {"passed": False, "stale": False})


class DatasetTests(unittest.TestCase):
    def test_scripted_facts_satisfy_their_probes(self) -> None:
        for conv in ev.load_conversations():
            opening, update = conv["rounds"][0], conv["rounds"][1 + ev.FILLER_ROUNDS[conv["length"]] // 3]
            for probe in conv["probes"]:
                if probe["kind"] not in ("changed", "stable"):
                    continue
                with self.subTest(conv=conv["id"], ask=probe["ask"]):
                    source = update if probe["kind"] == "changed" else opening
                    self.assertTrue(ev.score(probe, " ".join(source), [])["passed"])
                    self.assertTrue(ev.score(probe, probe["reference"], [])["passed"])
                    if probe["kind"] == "changed":
                        self.assertTrue(re.search(probe["stale"], ev.normalise(opening[0])))

    def test_filler_never_gives_an_answer_away(self) -> None:
        for conv in ev.load_conversations():
            count = ev.FILLER_ROUNDS[conv["length"]]
            filler = [r for i, r in enumerate(conv["rounds"]) if i not in (0, 1 + count // 3)]
            text = " ".join(a for pair in filler for a in pair)
            for probe in conv["probes"]:
                if "expect" in probe:
                    with self.subTest(conv=conv["id"], ask=probe["ask"]):
                        self.assertFalse(ev.score(probe, text, [])["passed"])


class ReplayTests(unittest.TestCase):
    def setUp(self) -> None:
        self.rounds = [["budget 8000", "noted"]] + [["q" * 100, "a" * 600] for _ in range(27)]
        self.priors: list = []

    def _summarize(self, turns, prior):
        self.priors.append(prior)
        return f"{prior or ''}{turns[0]['content'][:20]}", 10

    def test_merge_carries_the_first_summary(self) -> None:
        memory = ev.replay(self.rounds, "merge", self._summarize)
        self.assertGreaterEqual(memory["compressions"], 2)
        self.assertIsNone(self.priors[0])
        self.assertIn("budget 8000", memory["summary"])

    def test_overwrite_loses_it(self) -> None:
        memory = ev.replay(self.rounds, "overwrite", self._summarize)
        self.assertNotIn("budget 8000", memory["summary"])
        self.assertEqual(set(self.priors), {None})

    def test_full_keeps_every_turn(self) -> None:
        memory = ev.replay(self.rounds, "full", self._summarize)
        self.assertEqual(len(memory["history"]), 2 * len(self.rounds))
        self.assertEqual(self.priors, [])


if __name__ == "__main__":
    unittest.main()
