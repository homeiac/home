"""Generate the blog index from publication dates, never modification times."""

from datetime import date, datetime, timedelta
from pathlib import Path
import re
from zoneinfo import ZoneInfo


def publication_date(path: Path) -> date | None:
    """Read an explicit published date or the YYYY-MM-DD filename prefix."""
    text = path.read_text(encoding="utf-8")
    frontmatter = re.match(r"\A---\n(.*?)\n---(?:\n|$)", text, re.DOTALL)
    explicit = re.search(r"^published: ['\"]?(\d{4}-\d{2}-\d{2})['\"]?\s*$",
                         frontmatter[1], re.MULTILINE) if frontmatter else None
    match = explicit or re.match(r"(\d{4}-\d{2}-\d{2})-", path.name)
    return date.fromisoformat(match[1]) if match else None


def render_index(source: Path, today: date) -> str:
    """Group posts into this Pacific calendar week and the archive."""
    monday = today - timedelta(days=today.weekday())
    recent, earlier, supporting = [], [], []
    paths = [*(source / "blog").rglob("*.md"), *(source / "md").glob("blog-*.md")]
    for path in paths:
        docname = path.relative_to(source).with_suffix("").as_posix()
        if "assets" in path.relative_to(source).parts:
            supporting.append(docname)
            continue
        published = publication_date(path)
        item = (published or date.min, docname)
        if published and monday <= published <= today:
            recent.append(item)
        else:
            earlier.append(item)

    def toctree(names: list[str]) -> str:
        return ".. toctree::\n   :maxdepth: 1\n\n" + "".join(f"   {name}\n" for name in names) + "\n"

    result = "Recent posts\n------------\n\n"
    result += f"Published this week (starting {monday.isoformat()}, Pacific time).\n\n"
    result += toctree([name for _, name in sorted(recent, reverse=True)]) if recent else "No posts published this week.\n\n"
    result += "Earlier posts\n-------------\n\n"
    if earlier:
        result += toctree([name for _, name in sorted(earlier, reverse=True)])
    if supporting:
        result += "Supporting documents\n--------------------\n\n" + toctree(sorted(supporting))
    return result


def update_source(app, docname: str, content: list[str]) -> None:
    """Resolve the index placeholder on each Sphinx build."""
    if docname == "blog":
        today = datetime.now(ZoneInfo("America/Los_Angeles")).date()
        content[0] = content[0].replace(".. blog-posts-placeholder", render_index(Path(app.srcdir), today))


def outdated(app, env, added, changed, removed) -> list[str]:
    """Refresh dates and discovery even on incremental builds."""
    return ["blog"]


def setup(app) -> dict:
    """Register automatic blog generation with Sphinx."""
    app.connect("source-read", update_source)
    app.connect("env-get-outdated", outdated)
    return {"version": "1", "parallel_read_safe": True, "parallel_write_safe": True}
