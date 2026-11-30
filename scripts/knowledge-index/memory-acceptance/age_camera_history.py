"""Find suspect camera years using explicit date reviews in one authorized library."""

import re
from collections import defaultdict
from pathlib import PurePosixPath


def camera_clock_conflicts(rows, captures: dict, approved: dict, disputed: set) -> dict:
    """Return review evidence only. File counters do not establish an event date."""
    anchors = defaultdict(list)
    disputed_years = defaultdict(list)
    candidates = []
    for asset, path, checksum, make, model in rows:
        file = PurePosixPath(path)
        match = re.fullmatch(
            r"([A-Za-z][A-Za-z0-9]*[-_])(\d{3,8})(?:\(\d+\))?", file.stem
        )
        if not make or not model or not match:
            continue
        # Year folders are Takeout partitions of the same original library.
        folder = file.parent
        if re.fullmatch(r"Photos from \d{4}", folder.name):
            folder = folder.parent
        prefix, counter = match.groups()
        family = (
            folder,
            make.casefold(),
            model.casefold(),
            prefix.casefold(),
            len(counter),
            file.suffix.lower(),
        )
        number = int(counter)
        confirmed = approved.get(asset, {}).get("confirmed_capture_date")
        if confirmed and asset not in disputed:
            anchors[family].append((number, confirmed, asset))
            continue
        fact = captures.get(asset, {})
        if (
            fact.get("checksum") != checksum
            or fact.get("reliability") != "corroborated"
        ):
            continue
        date = fact["date"]
        if asset in disputed:
            disputed_years[(family, date[:4])].append(asset)
        else:
            candidates.append((family, number, date, asset))

    conflicts = {}
    for family, number, date, asset in candidates:
        disputed_assets = disputed_years.get((family, date[:4]))
        if not disputed_assets:
            continue
        # Require two distinct counter positions and increasing reviewed dates.
        # Restrict the contradiction to whole years, allowing timezone/day drift.
        references = sorted(
            row
            for row in anchors[family]
            if (row[0] < number and row[1][:4] > date[:4])
            or (row[0] > number and row[1][:4] < date[:4])
        )
        evidence = next(
            (
                [a[2], b[2]]
                for i, a in enumerate(references)
                for b in references[i + 1 :]
                if a[0] < b[0] and a[1] < b[1] and (a[0] < number) == (b[0] < number)
            ),
            None,
        )
        if evidence:
            conflicts[asset] = {
                "reviewed_anchors": evidence,
                "disputed_source": min(disputed_assets),
            }
    return conflicts
