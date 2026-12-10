"""Refresh the rounded public TRELLIS Studio milestones on the profile cards."""
import json
import os
from pathlib import Path
import re
import sys
from urllib.request import Request, urlopen
from xml.etree import ElementTree

API = "https://api.github.com/repos/yoslo59/TRELLIS-Studio"
ROOT = Path(__file__).resolve().parents[1]
SETUP = re.compile(r"TRELLIS-Studio-[0-9]+(?:\.[0-9]+)+-Setup-x64\.exe")


def get(path=""):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "yoslo59-profile-stats"}
    if token := os.environ.get("GH_TOKEN"):
        headers["Authorization"] = f"Bearer {token}"
    with urlopen(Request(API + path, headers=headers), timeout=30) as response:
        return json.load(response)


def count(value):
    if type(value) is not int or value < 0:
        raise ValueError("Invalid GitHub counter")
    return value


def collect(fetch=get):
    stars = count(fetch()["stargazers_count"])
    assets = {}
    for page in range(1, 101):
        releases = fetch(f"/releases?per_page=100&page={page}")
        if not isinstance(releases, list):
            raise ValueError("Expected a release list")
        for release in releases:
            if release["draft"] is not False or release["prerelease"] is not False:
                continue
            if not isinstance(release["assets"], list):
                raise ValueError("Expected a release asset list")
            for asset in release["assets"]:
                if SETUP.fullmatch(asset["name"]) and asset["state"] == "uploaded":
                    asset_id = count(asset["id"])
                    downloads = count(asset["download_count"])
                    assets[asset_id] = downloads
        if len(releases) < 100:
            break
    else:
        raise ValueError("Unexpected release pagination")
    if not assets:
        raise ValueError("No matching stable Windows installers found")
    return stars, sum(assets.values())


def milestone(value, step):
    return f"{value // step * step:,}+" if value >= step else f"{value:,}"


def replace_once(source, pattern, replacement):
    result, matches = re.subn(pattern, lambda match: match[1] + replacement + match[2], source)
    if matches != 1:
        raise ValueError("A statistics card or README entry no longer matches its template")
    return result


def update(root, stars, downloads):
    readme = root / "README.md"
    original = readme.read_text(encoding="utf-8")
    markdown = original
    changes = {}
    for key, label, alt, value in (
        ("stars", "GitHub stars", "GitHub stars", milestone(stars, 50)),
        ("downloads", "Windows Setup downloads", "downloads of stable Windows installers", milestone(downloads, 500)),
    ):
        card = root / "assets" / f"studio-stats-{key}.svg"
        artwork = card.read_text(encoding="utf-8")
        updated = replace_once(artwork, r'(aria-label=")[\d,+]+([^"]*")', value)
        updated = replace_once(updated, r"(<title>)[\d,+]+([^<]*</title>)", value)
        updated = replace_once(updated, r'(<text x="78"[^>]+>)[\d,+]+(</text>)', value)
        xml = ElementTree.fromstring(updated)
        if xml.attrib["aria-label"] != f"{value} {label}":
            raise ValueError("Unexpected card label")
        markdown = replace_once(markdown, r'(alt=")[\d,+]+( ' + re.escape(alt) + r'")', value)
        if updated != artwork:
            changes[card] = updated
    if markdown != original:
        changes[readme] = markdown
    for path, contents in changes.items():
        path.write_text(contents, encoding="utf-8", newline="\n")
    return len(changes)


if __name__ == "__main__":
    try:
        stars, downloads = collect()
        files = update(ROOT, stars, downloads)
        print(f"Public counts: {stars:,} stars / {downloads:,} Windows Setup downloads. Updated {files} file(s).")
    except (OSError, ValueError, KeyError, TypeError) as error:
        sys.exit(f"Stats refresh failed ({type(error).__name__}); no changes will be published.")
