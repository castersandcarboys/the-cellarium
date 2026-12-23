"""Turn the `ingredients` and `process` frontmatter into a table and a numbered list,
tag recipes by style and substyle, and build the "Browse by style" page.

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


def style_tags(data, folder):
    """Return (name, tag) pairs for a recipe's styles and substyles."""
    pairs = []
    for key in ("style", "substyle"):
        values = data.get(key) or []
        for value in values if isinstance(values, list) else [values]:
            name = " ".join(str(value).split())
            # A slash would nest the tag, and other punctuation does not belong in one.
            slug = "-".join(re.findall(r"[\w]+", name))
            if slug and (name, f"{folder}/{slug}") not in pairs:
                pairs.append((name, f"{folder}/{slug}"))
    return pairs


def add_tags(frontmatter, data, tags):
    """Rewrite the frontmatter with the style tags added to any existing tags."""
    existing = data.get("tags") or []
    if not isinstance(existing, list):
        existing = [part.strip() for part in str(existing).split(",")]
    merged = dict(data, tags=list(dict.fromkeys([*existing, *tags])))
    dumped = yaml.safe_dump(merged, sort_keys=False, allow_unicode=True)
    return f"---\n{dumped}---"


def convert(text, folder):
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
    tags = [tag for _, tag in style_tags(data, folder)]
    if not sections and not tags:
        return None
    header = match.group(0).rstrip("\n")
    if tags:
        header = add_tags(header, data, tags)

    body = text[match.end():].strip("\n")
    # Keep a callout at the very top (such as the Batch Stats infobox) above the recipe.
    callout = re.match(r"\A>[ \t]*\[!.*(?:\n>.*)*", body)
    top = callout.group(0) if callout else ""
    notes = body[len(top):].strip("\n")
    if sections and notes and not notes.startswith("#"):
        notes = "## Notes\n\n" + notes

    parts = [header, top, *sections, notes]
    return "\n\n".join(part for part in parts if part) + "\n"


def browse_page(found):
    """Build the "Browse by style" page from {folder: {(name, tag): count}}."""
    parts = ["---\ntitle: Browse by style\n---"]
    for folder in FOLDERS:
        if found.get(folder):
            links = [
                f"- [{name}](tags/{tag}) ({count})"
                for (name, tag), count in sorted(found[folder].items())
            ]
            parts.append(f"## {folder}\n\n" + "\n".join(links))
    if len(parts) == 1:
        parts.append("No recipes have a style yet.")
    return "\n\n".join(parts) + "\n"


def main(content_dir):
    found = {}
    for folder in FOLDERS:
        for path in sorted(Path(content_dir, folder).rglob("*.md")):
            if path.name == "index.md":
                continue
            try:
                text = path.read_text(encoding="utf-8-sig")
                new_text = convert(text, folder)
                match = re.match(r"\A---[ \t]*\n(.*?)\n---", text, re.DOTALL)
                data = (yaml.safe_load(match.group(1)) if match else None) or {}
                for pair in style_tags(data, folder):
                    counts = found.setdefault(folder, {})
                    counts[pair] = counts.get(pair, 0) + 1
            except yaml.YAMLError as error:
                # Leave one bad file as it is rather than stopping the whole site.
                print(f"::warning file={path}::Could not read frontmatter: {error}".replace("\n", " "))
                continue
            if new_text:
                path.write_text(new_text, encoding="utf-8")
                print(f"Added recipe sections to {path}")
    Path(content_dir, "browse-by-style.md").write_text(browse_page(found), encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "content")