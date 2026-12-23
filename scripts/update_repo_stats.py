#!/usr/bin/env python3
"""Refresh profile repository counts, language table, and charts."""

import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

OWNER = "sumeethibare"
API = "https://api.github.com"
README = Path("README.md")

AREAS = {
    "TypeScript": "Web and product development",
    "JavaScript": "Web and product development",
    "PHP": "Web and product development",
    "Hack": "Web and product development",
    "CSS": "Web and product development",
    "SCSS": "Web and product development",
    "HTML": "Web and product development",
    "Kotlin": "Mobile development",
    "Java": "Mobile development",
    "AIDL": "Mobile development",
    "C++": "Robotics and systems",
    "C": "Robotics and systems",
    "CMake": "Robotics and systems",
    "Python": "AI and scripting",
    "Shell": "AI and scripting",
}

COLORS = {
    "Web and product development": "#0e75b6",
    "Mobile development": "#7f52ff",
    "Robotics and systems": "#00a884",
    "AI and scripting": "#d98c00",
    "Other detected formats": "#89929d",
}


def api_get(url, token):
    request = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "profile-repository-statistics",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.load(response), response.headers.get("Link", "")
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"GitHub API returned HTTP {error.code}: {detail}") from error


def pages(url, token):
    while url:
        result, link_header = api_get(url, token)
        yield from result
        match = re.search(r'<([^>]+)>;\s*rel="next"', link_header)
        url = match.group(1) if match else None


def category(language):
    return AREAS.get(language, "Other detected formats")


def svg_chart(languages, theme):
    background, foreground = (
        ("#ffffff", "#24292f") if theme == "light" else ("#0d1117", "#e6edf3")
    )
    width = 900
    row_height = 30
    top = 56
    bottom = 22
    height = top + row_height * len(languages) + bottom
    max_count = max((count for _, count, _ in languages), default=1)
    bar_start = 235
    bar_width = 560
    scale = bar_width / max_count
    rows = []
    for index, (language, count, area) in enumerate(languages):
        y = top + index * row_height
        escaped = (
            language.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
        )
        rows.append(
            f'<text x="16" y="{y + 16}" fill="{foreground}" '
            f'font-size="13">{escaped}</text>'
            f'<rect x="{bar_start}" y="{y + 3}" width="{count * scale:.1f}" '
            f'height="17" rx="4" fill="{COLORS[area]}"/>'
            f'<text x="{bar_start + count * scale + 8:.1f}" y="{y + 16}" '
            f'fill="{foreground}" font-size="12">{count}</text>'
        )
    title = "Repositories per language"
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" '
        f'height="{height}" viewBox="0 0 {width} {height}">'
        f'<rect width="100%" height="100%" fill="{background}"/>'
        f'<text x="16" y="30" fill="{foreground}" font-size="18" '
        f'font-family="sans-serif" font-weight="bold">{title}</text>'
        f'<g font-family="sans-serif">{"".join(rows)}</g></svg>\n'
    )


def replace_block(text, start_marker, end_marker, content):
    pattern = re.compile(
        rf"(?s){re.escape(start_marker)}.*?{re.escape(end_marker)}"
    )
    replacement = f"{start_marker}\n{content.rstrip()}\n{end_marker}"
    updated, count = pattern.subn(lambda _: replacement, text, count=1)
    if count != 1:
        raise RuntimeError(f"Expected exactly one {start_marker} block in README.md")
    return updated


def main():
    token = os.environ.get("GH_TOKEN")
    if not token:
        raise RuntimeError(
            "GH_TOKEN is required. Add a fine-grained token with read-only "
            "Metadata access as the REPO_STATS_TOKEN Actions secret."
        )

    repos_url = f"{API}/user/repos?affiliation=owner&visibility=all&per_page=100"
    repos = [
        repo
        for repo in pages(repos_url, token)
        if repo.get("owner", {}).get("login", "").lower() == OWNER.lower()
    ]
    language_repos = Counter()
    language_bytes = defaultdict(int)
    for repo in repos:
        encoded_name = urllib.parse.quote(repo["full_name"], safe="/")
        language_map, _ = api_get(f"{API}/repos/{encoded_name}/languages", token)
        for language, size in language_map.items():
            language_repos[language] += 1
            language_bytes[language] += size

    language_rows = sorted(
        (
            (language, language_repos[language], category(language))
            for language in language_repos
        ),
        key=lambda row: (-language_bytes[row[0]], row[0].lower()),
    )
    public = sum(not repo["private"] for repo in repos)
    private = len(repos) - public

    counts = (
        f"![Total repositories](https://img.shields.io/badge/total%20repositories-"
        f"{len(repos)}-181717) "
        f"![Public repositories](https://img.shields.io/badge/public%20repositories-"
        f"{public}-0e75b6) "
        f"![Private repositories](https://img.shields.io/badge/private%20repositories-"
        f"{private}-blue)\n\n"
        f"**{len(repos)} repositories total:** {public} public and {private} private. "
        f"[View public repositories](https://github.com/{OWNER}?tab=repositories)"
    )
    rows = [
        "| Area | Language / file type | Repositories |",
        "| --- | --- | ---: |",
    ]
    rows.extend(
        f"| {area} | {language} | {count} |"
        for language, count, area in language_rows
    )
    table = "\n".join(rows)

    readme = README.read_text(encoding="utf-8")
    readme = replace_block(
        readme, "<!-- REPO_COUNTS:START -->", "<!-- REPO_COUNTS:END -->", counts
    )
    language_content = (
        '<p align="center">\n'
        '  <picture>\n'
        '    <source media="(prefers-color-scheme: dark)" '
        'srcset="assets/languages-dark.svg">\n'
        '    <img src="assets/languages-light.svg" alt="Languages chart" width="700">\n'
        '  </picture>\n'
        '</p>\n\n'
        '<details>\n<summary><b>View full table</b></summary>\n\n'
        f"{table}\n\n</details>"
    )
    readme = replace_block(
        readme,
        "<!-- REPO_LANGUAGES:START -->",
        "<!-- REPO_LANGUAGES:END -->",
        language_content,
    )
    README.write_text(readme, encoding="utf-8")

    assets = Path("assets")
    assets.mkdir(exist_ok=True)
    for theme in ("light", "dark"):
        (assets / f"languages-{theme}.svg").write_text(
            svg_chart(language_rows, theme), encoding="utf-8"
        )
    print(
        f"Updated README for {len(repos)} repositories "
        f"({public} public, {private} private), "
        f"including {len(language_rows)} detected languages."
    )


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, urllib.error.URLError) as error:
        print(f"Repository statistics update failed: {error}", file=sys.stderr)
        sys.exit(1)
