"""Turn the `ingredients` and `process` frontmatter into a table and a numbered list,
tag recipes by style and substyle, and build the "Browse by style" page.

Runs in the deploy workflow just before Quartz builds. It edits only the build
machine's copy of the recipes, so nothing is committed back to the repo.
"""
import html
import json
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


def abv_value(data):
    """A typed ABV wins. Otherwise work it out from OG and FG, or say TBD."""
    if data.get("abv") not in (None, ""):
        return data["abv"]
    try:
        og, fg = float(data.get("og")), float(data.get("fg"))
    except (TypeError, ValueError):
        return "TBD"
    # Readings outside this range are typos, such as 53 instead of 1.053.
    if not (0.98 <= fg <= og <= 1.2):
        return "TBD"
    return round((og - fg) * 131.25, 1)


def gravities(data):
    """OG and FG as text with three decimals, so 1.05 reads as 1.050."""
    shown = {}
    for key in ("og", "fg"):
        try:
            shown[key] = f"{float(data.get(key)):.3f}"
        except (TypeError, ValueError):
            pass
    return shown


def add_tags(frontmatter, data, tags):
    """Rewrite the frontmatter with the ABV and any style tags added."""
    existing = data.get("tags") or []
    if not isinstance(existing, list):
        existing = [part.strip() for part in str(existing).split(",")]
    merged = dict(data, abv=abv_value(data), **gravities(data))
    if tags:
        merged["tags"] = list(dict.fromkeys([*existing, *tags]))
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
    fill_abv = data.get("abv") in (None, "")
    rewrite = bool(tags or fill_abv or gravities(data))
    if not sections and not rewrite:
        return None
    header = match.group(0).rstrip("\n")
    if rewrite:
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


def as_list(value):
    values = value if isinstance(value, list) else [value]
    return [" ".join(str(v).split()) for v in values if v not in (None, "")]


ABV_RANGES = ["0-5%", "6-10%", "Over 10%"]


def abv_range(value):
    """Sort an ABV into its filter range. 5.9 counts as 0-5, and 10.0 as 6-10."""
    try:
        abv = float(str(value).strip().rstrip("%"))
    except ValueError:
        return []
    if abv < 6:
        return [ABV_RANGES[0]]
    return [ABV_RANGES[1] if abv <= 10 else ABV_RANGES[2]]


def form_options(config_path):
    """Read every style and substyle choice from the Pages CMS form config."""
    options = {"style": set(), "substyle": set()}
    config = yaml.safe_load(Path(config_path).read_text(encoding="utf-8-sig"))
    for collection in config.get("content", []):
        for field in collection.get("fields", []):
            if field.get("name") in options:
                values = (field.get("options") or {}).get("values") or []
                options[field["name"]].update(
                    str(v.get("value") if isinstance(v, dict) else v) for v in values
                )
    return {key: sorted(values, key=str.casefold) for key, values in options.items()}


def style_tree(builder_path, recipes):
    """(drink, style, substyle) rows: the builder's lists plus what recipes use."""
    text = Path(builder_path).read_text(encoding="utf-8-sig")
    match = re.search(r"const DATA = (.*?);\r?\n", text)
    rows = [tuple(row) for row in json.loads(match.group(1))["styles"]] if match else []
    for recipe in recipes:
        for style in recipe["style"]:
            for substyle in recipe["substyle"] or [""]:
                rows.append((recipe["drink"][0], style, substyle))
    return list(dict.fromkeys(rows))


def narrowing_css(ids, tree):
    """Trim the Style and Substyle boxes to what fits the ticks so far.

    Returns the CSS rules and the labels that have links, as (box, name) pairs.
    """
    def ticked(box, name):
        """Matches when this option is ticked, or nothing in its box is."""
        return (f":is(:has(#{ids[box, name]}:checked),"
                f":not(:has(input[id^=rf-{box}-]:checked)))")

    rules, linked = [], set()
    for drink, style, substyle in tree:
        if ("drink", drink) not in ids or ("style", style) not in ids:
            continue
        linked.add(("style", style))
        number = ids["style", style]
        rules.append(f".rf{ticked('drink', drink)} label.for-{number}{{display:flex}}")
        if ("substyle", substyle) in ids:
            linked.add(("substyle", substyle))
            number = ids["substyle", substyle]
            rules.append(
                f".rf{ticked('drink', drink)}{ticked('style', style)} "
                f"label.for-{number}{{display:flex}}"
            )
    hide = [
        f".rf:has(input[id^=rf-{above}-]:checked) .rf-box-{box} label.rf-linked{{display:none}}"
        for above, box in (("drink", "style"), ("drink", "substyle"), ("style", "substyle"))
    ]
    # A ticked option always stays in sight, so it can be unticked.
    keep = [".rf .rf-list label:has(input:checked){display:flex!important}"]
    return hide + list(dict.fromkeys(rules)) + keep, linked


def browse_page(recipes, options, tree):
    """Build the filter page. The checkboxes work with CSS alone, no JavaScript."""
    groups = [
        ("drink", "Drink", FOLDERS),
        ("style", "Style", options["style"]),
        ("substyle", "Substyle", options["substyle"]),
        ("abv", "ABV", ABV_RANGES),
    ]
    # Also offer values that recipes use but the form no longer lists.
    groups = [
        (key, label, list(dict.fromkeys([*names, *(v for r in recipes for v in r[key])])))
        for key, label, names in groups
    ]
    css = [
        ".rf-boxes{display:flex;flex-wrap:wrap;gap:.75rem;margin:1rem 0}",
        ".rf-box{flex:1 1 5rem;min-width:0;border:1px solid var(--lightgray);border-radius:8px;padding:.6rem .8rem}",
        # Drink and ABV have short choices, so they stay narrow and leave room for the others.
        ".rf-box-drink,.rf-box-abv{flex:0 0 auto}",
        "@media (max-width:600px){.rf-boxes .rf-box{flex:1 1 100%}}",
        ".rf-title{font-weight:700;margin-bottom:.4rem}",
        ".rf-list{max-height:14rem;overflow-y:auto}",
        ".rf-list label{display:flex;gap:.5rem;align-items:baseline;cursor:pointer;padding:.1rem 0}",
        # Quartz hides plain checkboxes in this spot, so draw the browser's own.
        ".rf-list input[type=checkbox]{appearance:auto;-webkit-appearance:checkbox;"
        "flex:none;width:1rem;height:1rem;margin:0;opacity:1;position:static;"
        "pointer-events:auto;accent-color:var(--secondary);transform:translateY(.15rem)}",
        ".rf-list input[type=checkbox]::after{content:none}",
        ".rf{counter-reset:rf-count}",
        ".rf-hit{counter-increment:rf-count;border-bottom:1px solid var(--lightgray)}",
        '.rf-total::after{content:"Results: " counter(rf-count);font-weight:700}',
    ]
    boxes = []
    ids = {
        (key, name): f"rf-{key}-{number}"
        for key, _, names in groups
        for number, name in enumerate(names)
    }
    narrow, linked = narrowing_css(ids, tree)
    for key, label, names in groups:
        rows = []
        for name in names:
            ident = ids[key, name]
            marks = f"for-{ident}" + (" rf-linked" if (key, name) in linked else "")
            count = sum(name in recipe[key] for recipe in recipes)
            rows.append(
                f'<label class="{marks}"><input type="checkbox" id="{ident}">'
                f"<span>{html.escape(name)} ({count})</span></label>"
            )
            # Within a box, any ticked option is enough.
            css.append(f".rf:has(#{ident}:checked) .rf-{key}.{ident}{{display:contents}}")
        # Once a box has a tick, hide whatever does not match it.
        css.insert(0, f".rf:has(input[id^=rf-{key}-]:checked) .rf-{key}{{display:none}}")
        boxes.append(
            f'<div class="rf-box rf-box-{key}"><div class="rf-title">{label}</div>'
            f'<div class="rf-list">{"".join(rows)}</div></div>'
        )

    css += narrow

    parts = [
        "---\ntitle: Browse by style\n---",
        '<div class="rf">',
        "<style>" + "".join(css) + "</style>",
        '<div class="rf-boxes">' + "".join(boxes) + "</div>",
    ]
    for recipe in recipes:
        # One wrapper per box, so a recipe must pass all three.
        for key, _, _ in groups:
            classes = " ".join(ids[key, value] for value in recipe[key])
            parts.append(f'<div class="rf-{key} {classes}">')
        abv = [f'{str(recipe["strength"]).rstrip("%")}% ABV'] if recipe["abv"] else ["ABV TBD"]
        details = ", ".join([*recipe["drink"], *recipe["style"], *recipe["substyle"], *abv])
        title = re.sub(r"([\\\[\]*_`<>])", r"\\\1", recipe["title"])
        details = re.sub(r"([\\\[\]*_`<>])", r"\\\1", details)
        parts.append(f'<div class="rf-hit">\n\n[{title}](<{recipe["path"]}>) · {details}\n\n</div>')
        parts.append("</div>" * len(groups))
    parts.append('<p class="rf-total"></p>')
    parts.append("</div>")
    return "\n\n".join(parts) + "\n"


def recent_list(recipes, limit=6):
    """Newest brew date first. Recipes without a date go last."""
    if not recipes:
        return "No recipes yet. The first batch is coming."
    newest = sorted(recipes, key=lambda recipe: recipe["brewed"], reverse=True)[:limit]
    rows = []
    for recipe in newest:
        title = re.sub(r"([\\\[\]*_`<>])", r"\\\1", recipe["title"])
        details = ", ".join([*recipe["drink"], *recipe["style"]])
        details = re.sub(r"([\\\[\]*_`<>])", r"\\\1", details)
        brewed = f' · brewed {recipe["brewed"]}' if recipe["brewed"] else ""
        rows.append(f'- [{title}](<{recipe["path"]}>) · {details}{brewed}')
    return "\n".join(rows)


def main(content_dir):
    recipes = []
    for folder in FOLDERS:
        for path in sorted(Path(content_dir, folder).rglob("*.md")):
            if path.name == "index.md":
                continue
            try:
                text = path.read_text(encoding="utf-8-sig")
                new_text = convert(text, folder)
                match = re.match(r"\A---[ \t]*\n(.*?)\n---", text, re.DOTALL)
                data = (yaml.safe_load(match.group(1)) if match else None) or {}
            except yaml.YAMLError as error:
                # Leave one bad file as it is rather than stopping the whole site.
                print(f"::warning file={path}::Could not read frontmatter: {error}".replace("\n", " "))
                continue
            recipes.append(
                {
                    "title": str(data.get("title") or path.stem),
                    "path": path.relative_to(content_dir).as_posix(),
                    "drink": [folder],
                    "brewed": str(data.get("brew_date") or ""),
                    "style": as_list(data.get("style")),
                    "substyle": as_list(data.get("substyle")),
                    "abv": abv_range(abv_value(data)),
                    "strength": abv_value(data),
                }
            )
            if new_text:
                path.write_text(new_text, encoding="utf-8")
                print(f"Added recipe sections to {path}")
    home = Path(content_dir, "index.md")
    home_text = home.read_text(encoding="utf-8-sig")
    home.write_text(home_text.replace("%%recent%%", recent_list(recipes)), encoding="utf-8")
    recipes.sort(key=lambda recipe: recipe["title"].casefold())
    options = form_options(Path(__file__).resolve().parent.parent / ".pages.yml")
    tree = style_tree(Path(__file__).resolve().parent.parent / "builder" / "index.html", recipes)
    page = browse_page(recipes, options, tree)
    Path(content_dir, "browse-by-style.md").write_text(page, encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "content")