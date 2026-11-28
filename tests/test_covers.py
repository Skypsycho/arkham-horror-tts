"""Cover strips behind the sidebar rows: rendered from the guide's first page,
on import or on first request, and listed in /api/library."""
import json

import pytest
from PIL import Image

import app as appmod
import covers

CARCOSA_PDF = "ahc68_campaign_guide_v4-compressed.pdf"  # its catalog file name


def make_pdf(path):
    # A one-page "guide": red top half, blue bottom half
    img = Image.new("RGB", (612, 792), (200, 30, 30))
    img.paste((30, 30, 200), (0, 396, 612, 792))
    img.save(path, "PDF")


@pytest.fixture
def env(tmp_path, monkeypatch):
    data_dir, uploads = tmp_path / "data", tmp_path / "uploads"
    data_dir.mkdir()
    uploads.mkdir()
    monkeypatch.setattr(appmod, "DATA_DIR", data_dir)
    monkeypatch.setattr(appmod, "AUDIO_DIR", tmp_path / "audio")
    monkeypatch.setattr(appmod, "UPLOAD_DIR", uploads)
    monkeypatch.setattr(appmod, "COVERS_DIR", data_dir / "_covers")
    monkeypatch.setattr(appmod, "CAMPAIGN_META_FILE", data_dir / "_campaign_meta.json")
    monkeypatch.setitem(appmod.app.config, "AUTH_DISABLED", True)
    for cid in ("the_path_to_carcosa", "my_homebrew"):
        (data_dir / f"{cid}.json").write_text(json.dumps([]), encoding="utf-8")
    return appmod.app.test_client(), data_dir, uploads


def library_covers(client):
    return {c["id"]: c["cover"] for c in client.get("/api/library").json}


def test_no_pdf_no_cover(env):
    client, _, _ = env
    assert library_covers(client) == {"the_path_to_carcosa": None, "my_homebrew": None}
    assert client.get("/api/campaign/the_path_to_carcosa/cover.jpg").status_code == 404
    assert client.get("/api/campaign/nope/cover.jpg").status_code == 404


def test_catalog_cover_rendered_on_first_request(env):
    client, data_dir, uploads = env
    make_pdf(uploads / CARCOSA_PDF)
    url = library_covers(client)["the_path_to_carcosa"]
    assert url.startswith("/api/campaign/the_path_to_carcosa/cover.jpg?v=")
    r = client.get(url)
    assert r.status_code == 200 and r.mimetype == "image/jpeg"
    r.close()
    saved = data_dir / "_covers" / f"the_path_to_carcosa-r{covers.COVER_REV}.jpg"
    with Image.open(saved) as img:
        assert img.width == covers.STRIP_WIDTH
        assert img.height == round(covers.STRIP_WIDTH * covers.STRIP_ASPECT)
    # now versioned by the saved file
    assert library_covers(client)["the_path_to_carcosa"].endswith(f"v={int(saved.stat().st_mtime)}")


def test_uploaded_guide_remembers_its_pdf(env, monkeypatch):
    client, data_dir, uploads = env
    make_pdf(uploads / "homebrew-guide.pdf")
    monkeypatch.setattr(appmod, "extract_sections", lambda path: [])
    with open(uploads / "homebrew-guide.pdf", "rb") as f:
        r = client.post("/api/extract", data={"pdf": (f, "homebrew-guide.pdf"), "campaign_name": "My Homebrew"},
                        content_type="multipart/form-data")
    assert r.status_code == 200
    assert (data_dir / "_covers" / f"my_homebrew-r{covers.COVER_REV}.jpg").exists()
    assert library_covers(client)["my_homebrew"]

    client.delete("/api/campaign/my_homebrew", json={"keep_audio": True})
    assert not list((data_dir / "_covers").glob("my_homebrew-*"))


def test_crop_center_comes_from_the_guide(tmp_path, monkeypatch):
    pdf = tmp_path / "guide.pdf"
    make_pdf(pdf)
    monkeypatch.setitem(covers.GUIDE_CENTERS, "guide", 0.9)  # inside the blue half
    out = covers.render_cover(pdf, tmp_path / "out.jpg")
    with Image.open(out) as img:
        r, g, b = img.convert("RGB").getpixel((img.width // 2, img.height // 2))
    assert b > 150 and r < 80
