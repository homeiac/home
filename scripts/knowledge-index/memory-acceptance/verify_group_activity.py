"""Check the served group and per-person controls in an isolated local browser."""

import argparse
import json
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
        seen = set()
        expected_groups = {}
        individual_clicks = 0
        for row in rows.all():
            subject = row.locator("button[data-immich-face-id]").first
            fid = subject.get_attribute("data-immich-face-id")
            assert fid in saved["people"] and fid not in seen
            seen.add(fid)
            subject.click()
            assert article.locator(".box").get_attribute("data-immich-face-id") == fid
            actions = row.locator("button[data-action]")
            assert actions.count() == len(saved["people"][fid])
            for button, action in zip(actions.all(), saved["people"][fid], strict=True):
                targets = tuple(
                    (t["preposition"], t["face"]) for t in action["targets"]
                )
                key = (action["action"], action["code"], targets)
                expected_groups.setdefault(key, set()).add(fid)
                assert button.get_attribute("data-action-code") == action["code"]
                button.click()
                expected = {fid} | {face for _, face in targets}
                assert native_highlights(article) == expected
                individual_clicks += 1
        group_rows = article.locator("p[data-group-summary]")
        assert group_rows.count() == len(expected_groups)
        sentences = []
        for row, (key, actors) in zip(
            group_rows.all(), sorted(expected_groups.items()), strict=True
        ):
            _, code, targets = key
            button = row.locator("button[data-action]")
            assert button.get_attribute("data-action-code") == code
            button.click()
            assert native_highlights(article) == actors | {f for _, f in targets}
            sentences.append(row.inner_text())
        browser.close()
    return {
        "asset": asset,
        "people": len(seen),
        "individual_action_clicks": individual_clicks,
        "group_action_clicks": len(sentences),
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
