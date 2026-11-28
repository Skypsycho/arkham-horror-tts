"""Campaign cover strips for the library sidebar.

Each campaign row shows a wide strip of its guide's cover art (the first
page of the campaign guide). The strip is rendered once from the PDF and
saved as a JPEG next to the campaign data.
"""

from pathlib import Path

import pypdfium2 as pdfium

# Bump to re-render every saved cover (e.g. after changing a crop below)
COVER_REV = 2

# Width of the saved strip in pixels: also shown behind the scenario panel's
# toolbar, which is ~1000px wide on a desktop
STRIP_WIDTH = 1200
# Height : width of the strip — between the normal row (~260×54) and the
# selected row (260×70); the browser crops the rest with background-size: cover
STRIP_ASPECT = 0.27

# Where the interesting part of page 1 is, as the vertical centre of the strip
# (fraction of the page height), per guide PDF (file name without .pdf).
# The FFG campaign guides frame the art in a band between the logo and the
# title; the default centre sits inside it.
DEFAULT_CENTER = 0.52
GUIDE_CENTERS = {
    "ahc66_campaign_guide_v6-compressed": 0.50,     # Dunwich: tree + covered bridge
    "ahc68_campaign_guide_v4-compressed": 0.52,     # Carcosa: the city across the lake
    "ahc73_campaign_guide_v2-compressed": 0.52,     # Forgotten Age: temple in the jungle
    "ahc70_the_scarlet_keys_campaign_guide-compressed": 0.55,  # Scarlet Keys: the chase
    "ahc100_campaign_guide-web": 0.33,              # Brethren of Ash: the burning tree-thing
    # Night of the Zealot's guide has no cover art: its first page is text
    # under the teal "Arkham Horror" banner, so use that banner.
    "night_of_the_zealot_campaign_guide": 0.065,
}


def render_cover(pdf_path, out_path):
    """Render the cover strip of pdf_path's first page to out_path (JPEG)."""
    pdf_path = Path(pdf_path)
    center = GUIDE_CENTERS.get(pdf_path.stem, DEFAULT_CENTER)
    doc = pdfium.PdfDocument(str(pdf_path))
    try:
        page = doc[0]
        width, _ = page.get_size()
        img = page.render(scale=STRIP_WIDTH / width).to_pil().convert("RGB")
    finally:
        doc.close()
    w, h = img.size
    strip_h = round(w * STRIP_ASPECT)
    top = round(center * h - strip_h / 2)
    top = max(0, min(h - strip_h, top))
    strip = img.crop((0, top, w, top + strip_h))
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_suffix(".part")
    strip.save(tmp, "JPEG", quality=82, optimize=True, progressive=True)
    tmp.replace(out_path)
    return out_path
