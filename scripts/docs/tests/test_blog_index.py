"""Regression tests for publication dates and calendar-week boundaries."""

from datetime import date
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from blog_index import render_index


class BlogIndexTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.source = Path(self.temp.name)

    def post(self, name: str, text: str = "# Post\n") -> None:
        path = self.source / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def recent(self, today: date) -> str:
        return render_index(self.source, today).split("Earlier posts")[0]

    def test_only_this_week_through_today_in_newest_first_order(self) -> None:
        for day in (22, 23, 26, 28, 29, 30):
            self.post(f"blog/2026-11-{day}-post.md")
        recent = self.recent(date(2026, 11, 28))
        for day in (23, 26, 28):
            self.assertIn(f"2026-11-{day}-post", recent)
        for day in (22, 29, 30):
            self.assertNotIn(f"2026-11-{day}-post", recent)
        self.assertLess(recent.index("28-post"), recent.index("26-post"))

    def test_editing_an_old_post_does_not_make_it_recent(self) -> None:
        self.post("blog/2025-12-11-old.md", "# Fixed today\n")
        self.assertIn("No posts published this week.", self.recent(date(2026, 11, 28)))
        self.assertIn("blog/2025-12-11-old", render_index(self.source, date(2026, 11, 28)))

    def test_explicit_publication_date_and_nested_posts(self) -> None:
        self.post("md/blog-legacy.md", "---\npublished: 2026-11-26\n---\n# Post\n")
        self.post("blog/nested/2026-11-27-post.md")
        self.post("blog/undated.md")
        recent = self.recent(date(2026, 11, 28))
        self.assertIn("md/blog-legacy", recent)
        self.assertIn("blog/nested/2026-11-27-post", recent)
        self.assertNotIn("undated", recent)

    def test_rollover_and_empty_week_across_year_boundary(self) -> None:
        self.post("blog/2026-12-31-post.md")
        self.assertIn("2026-12-31-post", self.recent(date(2027, 1, 3)))
        self.assertIn("No posts published this week.", self.recent(date(2027, 1, 4)))

    def test_supporting_documents_are_not_posts(self) -> None:
        self.post("blog/assets/2026-11-27-evidence.md")
        result = render_index(self.source, date(2026, 11, 28))
        self.assertNotIn("evidence", result.split("Supporting documents")[0])
        self.assertIn("blog/assets/2026-11-27-evidence", result)


if __name__ == "__main__":
    unittest.main()
