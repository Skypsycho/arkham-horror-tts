"""Print the "Æ" instruction bullets that follow each bold label in a campaign
guide (resolutions, interlude choices…), as a starting point for a campaign's
companion rules in campaign_rules/<id>.json.

Bullets are attributed to the last bold label in the PDF's text order, which
on two-column pages is not always the label above them: check each one against
the page before copying it into the rules.

    python tools/draft_effects.py uploads/<guide>.pdf [--json]
"""
import json
import re
import sys
from pathlib import Path

import pdfplumber

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from extract import _char_style, _prescan_scenarios  # noqa: E402


def _kind(char):
    font = char.get("fontname", "").lower()
    if "bodoni" in font and char["text"].strip():
        return "bullet"
    style = _char_style(char)
    if style in ("skip", "header"):
        return "skip"
    if style in ("bold", "sub_header"):
        return "bold"
    if style in ("italic", "bold_italic", "journal"):
        return "italic"
    return "regular"


def draft(pdf_path):
    out = []
    with pdfplumber.open(pdf_path) as pdf:
        headers = _prescan_scenarios(pdf)
        scenario = None
        for pno, page in enumerate(pdf.pages, 1):
            for name, _pos in headers.get(pno, []):
                scenario = name
            runs = []
            for c in page.chars:
                k = _kind(c)
                if k == "skip":
                    continue
                if runs and runs[-1][0] == k and k != "bullet":
                    runs[-1][1].append(c["text"])
                else:
                    runs.append((k, [c["text"]]))
            label, bullets, cur = None, [], None

            def flush():
                nonlocal cur
                if cur is not None:
                    t = re.sub(r"\s+", " ", "".join(cur)).strip()
                    if t:
                        bullets.append(t)
                cur = None

            for k, chars in runs:
                text = "".join(chars)
                if k == "bold" and text.strip().endswith(":") and len(text.strip()) < 120:
                    flush()
                    if label and bullets:
                        out.append({"page": pno, "scenario": scenario, "label": label,
                                    "bullets": bullets})
                    label, bullets = re.sub(r"\s+", " ", text).strip().rstrip(":"), []
                elif k == "bullet":
                    flush()
                    cur = []
                elif cur is not None:
                    if k == "italic":
                        cur.append("*" + text + "*")
                    else:
                        cur.append(text)
            flush()
            if label and bullets:
                out.append({"page": pno, "scenario": scenario, "label": label,
                            "bullets": bullets})
    return out


if __name__ == "__main__":
    items = draft(sys.argv[1])
    if "--json" in sys.argv:
        print(json.dumps(items, indent=1, ensure_ascii=False))
    else:
        for it in items:
            print(f"\n[{it['page']}] {it['scenario']} :: {it['label']}")
            for b in it["bullets"]:
                print("   -", b)
