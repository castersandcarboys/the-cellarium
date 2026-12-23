"""Turn the `ingredients` and `process` frontmatter into a table and a numbered list.

Runs in the deploy workflow just before Quartz builds. It edits only the build
machine's copy of the recipes, so nothing is committed back to the repo.
"""
import re
import sys
from pathlib import Path

import yaml

FOLDERS = ["Beer", "Cider", "Mead", "Wine"]


def cell(value):
    """Make a value safe to put in a Markdown table cell."""
    if value is None:
        return ""
    text = " ".join(str(value).split())
    return re.sub(r"(?<!\\)\|", r"\\|", text)


def ingredients_table(items):
    rows = []
    for item in items or []:
        if not isinstance(item, dict):
            continue
        row = [cell(item.get(key)) for key in ("ingredient", "quantity", "unit")]
        if any(row):
            rows.append("| " + " | ".join(row) + " |")
    if not rows:
        return ""
    header = ["## Recipe", "", "| Ingredient | Qty | Unit |", "| :--- | :--- | :--- |"]
    return "\n".join(header + rows)


def process_list(items):
    steps = []
    for item in items or []:
        text = item.get("step") if isinstance(item, dict) else item
        lines = [line.strip() for line in str(text or "").splitlines() if line.strip()]
        if lines:
            marker = f"{len(steps) + 1}. "
            steps.append(marker + ("\n" + " " * len(marker)).join(lines))
    return "## Process\n\n" + "\n".join(steps) if steps else ""


def convert(text):
    """Return the new file text, or None if there is nothing to add."""
    match = re.match(r"\A---[ \t]*\n(.*?)\n---[ \t]*(?:\n|\Z)", text, re.DOTALL)
    if not match:
        return None
    data = yaml.safe_load(match.group(1)) or {}
    sections = [
        part
        for part in (ingredients_table(data.get("ingredients")), process_list(data.get("process")))
        if part
    ]
    if not sections:
        return None

    body = text[match.end():].strip("\n")
    # Keep a callout at the very top (such as the Batch Stats infobox) above the recipe.
    callout = re.match(r"\A>[ \t]*\[!.*(?:\n>.*)*", body)
    top = callout.group(0) if callout else ""
    notes = body[len(top):].strip("\n")
    if notes and not notes.startswith("#"):
        notes = "## Notes\n\n" + notes

    parts = [match.group(0).rstrip("\n"), top, *sections, notes]
    return "\n\n".join(part for part in parts if part) + "\n"


def main(content_dir):
    for folder in FOLDERS:
        for path in sorted(Path(content_dir, folder).rglob("*.md")):
            if path.name == "index.md":
                continue
            try:
                new_text = convert(path.read_text(encoding="utf-8-sig"))
            except yaml.YAMLError as error:
                # Leave one bad file as it is rather than stopping the whole site.
                print(f"::warning file={path}::Could not read frontmatter: {error}".replace("\n", " "))
                continue
            if new_text:
                path.write_text(new_text, encoding="utf-8")
                print(f"Added recipe sections to {path}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "content")
