"""Offline regression checks for the actual app.py helper functions.
No Streamlit UI, Groq call, or real travel information is used.
Run: python -m unittest discover -s tests -v
"""
import ast
import json
import re
import unittest
from datetime import date, timedelta
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
tree = ast.parse((ROOT / "app.py").read_text(encoding="utf-8"))
names = {"is_open", "parse_json_response", "validate_plan"}
ns = {"json": json, "re": re, "timedelta": timedelta,
      "WEEKDAY_NAMES": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]}
nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
exec(compile(ast.Module(body=nodes, type_ignores=[]), str(ROOT / "app.py"), "exec"), ns)

class PlanTests(unittest.TestCase):
    def setUp(self):
        self.rows = pd.DataFrame([
            {"place_id": "A", "attraction": "Demo A", "entry_fee": 40, "visit_hours": 5, "open_days": "Mon-Sun"},
            {"place_id": "B", "attraction": "Demo B", "entry_fee": 30, "visit_hours": 4, "open_days": "Mon-Sun"},
            {"place_id": "C", "attraction": "Demo C", "entry_fee": 20, "visit_hours": 1, "open_days": "Tue"},
        ])

    def validate(self, days, budget=100):
        return ns["validate_plan"]({"days": days}, self.rows, 1, date(2026, 12, 14), budget)

    def test_malformed_day_rejected(self):
        errors, _ = self.validate([None])
        self.assertTrue(errors)

    def test_missing_place_ids_rejected(self):
        errors, _ = self.validate([{"notes": "nothing"}])
        self.assertTrue(errors)

    def test_explicit_empty_day_allowed(self):
        errors, plan = self.validate([{"place_ids": [], "notes": "No suitable stops"}])
        self.assertFalse(errors)
        self.assertEqual(plan["total_cost"], 0)

    def test_valid_cost_from_csv(self):
        errors, plan = self.validate([{"place_ids": ["A"], "cost": 0}])
        self.assertFalse(errors)
        self.assertEqual(plan["total_cost"], 40)

    def test_unknown_id(self):
        self.assertTrue(self.validate([{"place_ids": ["ZZ"]}])[0])

    def test_duplicate_id(self):
        self.assertTrue(self.validate([{"place_ids": ["A", "A"]}])[0])

    def test_closed_day(self):
        self.assertTrue(self.validate([{"place_ids": ["C"]}])[0])

    def test_hours(self):
        self.assertTrue(self.validate([{"place_ids": ["A", "B"]}])[0])

    def test_budget(self):
        self.assertTrue(self.validate([{"place_ids": ["A"]}], budget=39)[0])

    def test_fenced_json(self):
        self.assertEqual(ns["parse_json_response"]('```json\n{"days": []}\n```'), {"days": []})

if __name__ == "__main__":
    unittest.main()
