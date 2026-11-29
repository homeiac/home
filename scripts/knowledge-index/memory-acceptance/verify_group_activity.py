"""Check the served group and per-person controls in an isolated local browser."""

import argparse
import json
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path
from uuid import UUID

from playwright.sync_api import sync_playwright


def verify(root: Path, asset: str) -> dict:
    """Click each action and compare the rendered native boxes to saved face roles."""
    asset = str(UUID(asset))
    saved = json.loads((root / "reader-group-activity" / f"{asset}.json").read_text())
    base = "http://127.0.0.1:19482"
    with sync_playwright() as client:
        browser = client.chromium.launch(channel="chrome", headless=True)
        context = browser.new_context()
        context.add_cookies(
            [
                {
                    "name": "library",
                    "value": (root / "reader.key").read_text(),
                    "url": base,
                    "httpOnly": True,
                    "sameSite": "Strict",
                }
            ]
        )
        page = context.new_page()
        response = page.goto(f"{base}/?asset={asset}", wait_until="domcontentloaded")
        assert response and response.ok
        article = page.locator("article").filter(
            has=page.locator("p[data-group-person]")
        )
        article.wait_for()
        rows = article.locator("p[data-group-person]")
        assert rows.count() == len(saved["people"])
        with closing(
            sqlite3.connect((root / "library.sqlite3").as_uri() + "?mode=ro", uri=True)
        ) as db:
            record = db.execute(
                "SELECT card FROM reviewed WHERE photo=?", (asset,)
            ).fetchone()
        review = json.loads(record[0]) if record else {}
        expected = defaultdict(list)
        expected_group = []
        native = {
            u: f.get("immich_face_id") or f["face_id"]
            for u, f in review.get("faces", {}).items()
        }
        for claim in review.get("claims", []) + review.get("individual", []):
            for verb in (s for s in claim["spans"] if "verb" in s):
                faces = set(verb["roles"].values()) | {
                    p["face"] for p in verb.get("participants", [])
                }
                ref = (verb["code"], frozenset(native[f] for f in faces))
                expected[native[claim["subject"]]].append(ref)
                expected_group.append(ref)
        groups = defaultdict(set)
        for fid, actions in saved["people"].items():
            known = {code for code, _ in expected[fid]}
            for action in actions:
                if action["code"] in known:
                    continue
                targets = tuple(
                    (t["preposition"], t["face"]) for t in action["targets"]
                )
                groups[action["action"], action["code"], targets].add(fid)
                expected[fid].append(
                    (action["code"], frozenset({fid} | {f for _, f in targets}))
                )
        for (_, code, targets), actors in groups.items():
            expected_group.append((code, frozenset(actors | {f for _, f in targets})))

        def click_actions(container):
            observed = []
            for button in container.locator("button[data-action]").all():
                button.click()
                observed.append(
                    (
                        button.get_attribute("data-action-code"),
                        frozenset(native_highlights(article)),
                    )
                )
            return observed

        seen = set()
        individual_clicks = 0
        for row in rows.all():
            subject_id = row.get_attribute("data-subject")
            subject = row.locator(f'button[data-face="{subject_id}"]').first
            fid = subject.get_attribute("data-immich-face-id")
            assert fid in saved["people"] and fid not in seen
            seen.add(fid)
            subject.click()
            assert native_highlights(article) == {fid}
            clicked = click_actions(row)
            assert Counter(clicked) == Counter(expected[fid]), (
                "Individual action roles differ from saved evidence"
            )
            individual_clicks += len(clicked)
        group_rows = article.locator("p[data-group-summary]")
        clicked = [entry for row in group_rows.all() for entry in click_actions(row)]
        assert Counter(clicked) == Counter(expected_group), (
            "Combined action roles differ from saved evidence"
        )
        sentences = group_rows.all_text_contents()
        browser.close()
    return {
        "asset": asset,
        "people": len(seen),
        "individual_action_clicks": individual_clicks,
        "group_action_clicks": len(clicked),
        "summary": " ".join(sentences),
    }


def native_highlights(article):
    return set(
        article.locator(".box").evaluate_all(
            "(nodes) => nodes.map(n => n.dataset.immichFaceId)"
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--asset", required=True)
    args = parser.parse_args()
    print(json.dumps(verify(args.root, args.asset)))
