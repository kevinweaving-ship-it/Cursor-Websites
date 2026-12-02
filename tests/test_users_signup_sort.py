""" /users Super Admin: signed-up date + sort by name or date. """
from __future__ import annotations

import ast
import datetime as dt
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
API_PY = ROOT / "api.py"
API_COPY = ROOT / "api" / "api.py"


def _api_src() -> str:
    return API_PY.read_text(encoding="utf-8-sig")


def _load_label_helper():
    text = _api_src()
    tree = ast.parse(text, filename="api.py")
    wanted = {"_users_signed_up_label"}
    chunks = ["from datetime import datetime"]
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name in wanted:
            chunks.append(ast.get_source_segment(text, node))
    ns: dict = {}
    exec("\n\n".join(chunks), ns, ns)
    return SimpleNamespace(**{k: ns[k] for k in wanted})


def _page_users_admin_src() -> str:
    text = _api_src()
    return text.split("def page_users_admin", 1)[1].split("def api_open_regattas_unused_dup", 1)[0]


class UsersSignupSortTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src = _api_src()
        cls.page = _page_users_admin_src()
        cls.helpers = _load_label_helper()

    def test_api_copies_identical(self):
        self.assertEqual(API_PY.read_bytes(), API_COPY.read_bytes())

    def test_signed_up_label_format(self):
        fn = self.helpers._users_signed_up_label
        self.assertEqual(fn("2026-12-01"), "1 Dec 2026")
        self.assertEqual(fn("2026-01-10T20:50:46"), "10 Jan 2026")
        self.assertEqual(fn(""), "—")
        self.assertEqual(fn(None), "—")
        self.assertEqual(fn("—"), "—")
        self.assertEqual(fn(dt.date(2025, 3, 9).isoformat()), "9 Mar 2025")

    def test_row_has_sort_keys_and_visible_date(self):
        self.assertIn('data-name="', self.page)
        self.assertIn('data-date="', self.page)
        self.assertIn('title="Date signed up"', self.page)
        self.assertIn("ssa-user-date", self.page)
        self.assertIn("_users_signed_up_label", self.page)

    def test_sort_controls_and_url_state(self):
        self.assertIn('id="ssa-users-sort"', self.page)
        self.assertIn('data-sort="name"', self.page)
        self.assertIn('data-sort="date"', self.page)
        self.assertIn("data-label=\"Signed up\"", self.page)
        self.assertIn("p.set('sort',state.sort)", self.page)
        self.assertIn("p.set('dir',state.dir)", self.page)
        self.assertIn("function sortRows()", self.page)
        self.assertIn("state.sort==='date'", self.page)

    def test_keeps_gold_header_and_search(self):
        self.assertIn('_html_with_gold_header("Users | SailingSA"', self.page)
        self.assertIn('id="ssa-users-q"', self.page)
        self.assertNotIn("site-header", self.page)
        self.assertNotIn("gold-header.css", self.page)

    def test_inline_script_parses(self):
        js_chunks = []
        for node in ast.parse(self.src, filename="api.py").body:
            if isinstance(node, ast.FunctionDef) and node.name == "page_users_admin":
                for child in ast.walk(node):
                    if isinstance(child, ast.Assign):
                        names = [t.id for t in child.targets if isinstance(t, ast.Name)]
                        if "js" in names:
                            js_chunks.append(ast.get_source_segment(self.src, child))
        self.assertTrue(js_chunks)
        ns: dict = {}
        exec("js = ''\n" + "\n".join(js_chunks), ns, ns)
        js = ns["js"]
        self.assertTrue(js.startswith("<script>"))
        inner = js[len("<script>") : -len("</script>")]
        self.assertIn("function sortRows()", inner)
        self.assertIn("data-date", inner)


if __name__ == "__main__":
    unittest.main()
