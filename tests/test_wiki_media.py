import json

from docmem import export, vault, wiki_media

WIKITEXT = """{{Infobox spaceflight
| name = Apollo 99
| image = Apollo 99 launch.jpg
| image_caption = Liftoff of [[Saturn V|the rocket]]
| mass = {{convert|45|t}}
| operator = [[NASA]]
}}
'''Apollo 99''' was a mission.<ref>x</ref>
[[File:Crew_photo.jpg|thumb|upright=1.2|alt=Three men|The crew, with [[Gus Grissom|Grissom]] at left]]

== Crew ==
{| class="wikitable"
|+ Crew members
! Position !! Astronaut
|-
| Commander || [[Gus Grissom]]
|-
| rowspan=2 | Pilot || Ed White
|-
| Roger Chaffee
|-
| colspan=2 | Backup crew not named
|}

=== Training ===
{{multiple image
| image1 = Training 1.jpg | caption1 = In the simulator
| image2 = Training 2.png | caption2 = Water egress
}}
[[Image:Pad 34.jpg|left|200px]]
<gallery>
File:Gallery one.jpg|First view
File:Gallery two.jpg
Not a file line
</gallery>

== See also ==
[[File:Hidden.jpg|thumb|In a skipped section]]
"""


def test_extract_media_and_tables_by_section():
    found = wiki_media.extract("Apollo 99", WIKITEXT)
    media = [(m["section"], m["kind"], m["file"], m["caption"]) for m in found["media"]]
    assert media == [
        ("Apollo 99", "infobox", "Apollo 99 launch.jpg", "Liftoff of the rocket"),
        ("Apollo 99", "image", "Crew photo.jpg", "The crew, with Grissom at left"),
        ("Apollo 99 › Crew › Training", "multiple-image", "Training 1.jpg", "In the simulator"),
        ("Apollo 99 › Crew › Training", "multiple-image", "Training 2.png", "Water egress"),
        ("Apollo 99 › Crew › Training", "image", "Pad 34.jpg", ""),
        ("Apollo 99 › Crew › Training", "gallery", "Gallery one.jpg", "First view"),
        ("Apollo 99 › Crew › Training", "gallery", "Gallery two.jpg", ""),
        ("Apollo 99 › See also", "image", "Hidden.jpg", "In a skipped section"),
    ]
    infobox, table = found["tables"]
    assert infobox["kind"] == "infobox" and infobox["caption"] == "Infobox spaceflight"
    # image fields are media, not rows; value templates are rendered; links keep their text
    assert infobox["markdown"].splitlines() == [
        "| Field | Value |", "|---|---|", "| name | Apollo 99 |", "| mass | 45 t |", "| operator | NASA |"]
    assert table["section"] == "Apollo 99 › Crew" and table["caption"] == "Crew members"
    # the rowspan carries "Pilot" down; the colspan repeats its cell
    assert table["markdown"].splitlines() == [
        "**Crew members**", "", "| Position | Astronaut |", "|---|---|", "| Commander | Gus Grissom |",
        "| Pilot | Ed White |", "| Pilot | Roger Chaffee |", "| Backup crew not named | Backup crew not named |"]
    assert wiki_media.file_url("https://w.test/w/index.php", "A b.jpg", 320) == \
        "https://w.test/w/index.php?title=Special:FilePath/A_b.jpg&width=320"
    assert wiki_media.page_url("https://w.test/w/index.php", "A (b).jpg") == \
        "https://w.test/w/index.php?title=File:A_%28b%29.jpg"


def test_export_writes_media_json_and_thumbnails(tmp_path, monkeypatch):
    uri = "https://en.wikipedia.org/w/index.php?oldid=5"
    monkeypatch.setattr(export.sources, "revision_wikitext",
                        lambda u, sha: (WIKITEXT, "ok") if u == uri and sha == "abc" else (None, "changed"))
    fetched = []

    def fetch(url, *a, **kw):
        fetched.append(url)
        if "Hidden" in url:
            raise OSError("429 after retries")
        return b"<html>not an image" if "Pad_34" in url else b"\x89PNG fake"
    monkeypatch.setattr(export.sources, "fetch", fetch)
    sections = [{"path": "Apollo 99", "status": "ok", "text": "x", "extractor": "wikiplain/2", "doc_sha256": "abc"}]
    record = {"title": "Apollo 99", "uri": uri, "source_type": "other"}
    export.write_assets(record, sections, tmp_path / "a", media_width=320)
    assert record["wiki_media"] == {"status": "ok", "media": 8, "tables": 2, "files": 8,
                                    "thumbnails_saved": 6, "thumbnails_failed": 2}
    assert all(u.endswith("&width=320") for u in fetched) and len(fetched) == 8
    found = json.loads((tmp_path / "a" / "media.json").read_text())
    crew = found["media"][1]
    assert crew["local"] == "media/002-Crew_photo.png" and (tmp_path / "a" / crew["local"]).read_bytes() == b"\x89PNG fake"
    assert crew["page_url"] == "https://en.wikipedia.org/w/index.php?title=File:Crew_photo.jpg"
    assert "local" not in found["media"][4] and "error" in found["media"][7]
    # without a width nothing is downloaded; a changed revision writes nothing
    fetched.clear()
    export.write_assets(dict(record), sections, tmp_path / "b")
    assert fetched == [] and (tmp_path / "b" / "media.json").exists()
    changed = {"title": "Apollo 99", "uri": uri, "source_type": "other"}
    export.write_assets(changed, [{**sections[0], "doc_sha256": "other"}], tmp_path / "c")
    assert changed["wiki_media"] == {"status": "changed"} and not (tmp_path / "c" / "media.json").exists()


def test_vault_places_images_tables_and_infobox(tmp_path, monkeypatch):
    uri = "https://en.wikipedia.org/w/index.php?oldid=5"
    monkeypatch.setattr(export.sources, "revision_wikitext", lambda u, sha: (WIKITEXT, "ok"))
    monkeypatch.setattr(export.sources, "fetch", lambda url, *a, **kw: b"\x89PNG" if "Crew_photo" in url else None)
    out = tmp_path / "export"
    sections = [
        {"section_id": "s0", "uri": uri, "title": "Apollo 99", "path": "Apollo 99", "status": "ok",
         "text": "# Apollo 99\n\nApollo 99 was a mission.\n", "extractor": "wikiplain/2", "doc_sha256": "abc"},
        {"section_id": "s1", "uri": uri, "title": "Apollo 99", "path": "Apollo 99 › Crew", "status": "ok",
         "text": "## Crew\n", "extractor": "wikiplain/2", "doc_sha256": "abc"},
        {"section_id": "s2", "uri": uri, "title": "Apollo 99", "path": "Apollo 99 › Crew › Training", "status": "ok",
         "text": "### Training\n\nThey trained.\n", "extractor": "wikiplain/2", "doc_sha256": "abc"},
    ]
    record = {"number": 1, "title": "Apollo 99", "uri": uri, "source_type": "other", "status": "ok", "sections": 3,
              "original_uri": "https://en.wikipedia.org/wiki/Apollo_99"}
    export.write_assets(record, sections, out / "assets" / "000001", media_width=320)
    (out / "plan.json").write_text(json.dumps({"scope": "Moon", "documents": []}))
    (out / "documents.jsonl").write_text(json.dumps(record) + "\n")
    (out / "sections.jsonl").write_text("".join(json.dumps(s) + "\n" for s in sections))
    (out / "links.json").write_text(json.dumps({"links": []}))
    (out / "coverage.json").write_text(json.dumps({"generated_at": "2026-12-09T00:00:00+00:00", "check_only": False}))
    (out / "coverage.md").write_text("# Coverage\n")
    result = vault.write_vault(out, tmp_path / "v", indexes=False)
    note = (tmp_path / "v" / "Moon" / "Apollo 99.md").read_text()
    assert result["media_local"] == 1 and result["media_remote"] == 7 and result["tables"] == 2
    # the infobox is a folded callout under the source, with its image and fields
    assert "> [!abstract]- Infobox spaceflight\n> ![Liftoff of the rocket](https://en.wikipedia.org/w/index.php?" \
           "title=Special:FilePath/Apollo_99_launch.jpg&width=640)" in note
    assert "> | mass | 45 t |" in note
    # the saved thumbnail is embedded from the vault, with its caption and file page
    assert "Apollo 99 was a mission.\n\n![[Moon/_attachments/Apollo 99/media/002-Crew_photo.png|" \
           "The crew, with Grissom at left]]\n*The crew, with Grissom at left* · [Crew photo.jpg ↗](" in note
    assert "## Crew\n\n**Crew members**\n\n| Position | Astronaut |" in note
    # a skipped section's image goes to its nearest ancestor the note has
    assert note.index("Hidden.jpg") < note.index("## Crew") and "See also" not in note
    assert note.index("Gallery_one.jpg") > note.index("They trained.")
    check = vault.check_vault(tmp_path / "v")
    assert check["ok"], check["problems"]


def test_fetch_caps_retry_after_and_takes_a_number_of_tries(monkeypatch):
    import email.message
    import urllib.error

    from docmem import sources
    calls, slept = [], []

    def refuse(req, timeout=None, context=None):
        calls.append(req.full_url)
        headers = email.message.Message()
        headers["Retry-After"] = "3600"
        raise urllib.error.HTTPError(req.full_url, 429, "Too Many Requests", headers, None)
    monkeypatch.setattr(sources.urllib.request, "urlopen", refuse)
    monkeypatch.setattr(sources.time, "sleep", slept.append)
    try:
        sources.fetch("https://w.test/x", tries=2)
    except urllib.error.HTTPError as exc:
        assert exc.code == 429
    assert len(calls) == 2 and slept == [sources.MAX_RETRY_AFTER]


def test_export_media_skips_large_thumbnails_and_gives_up_on_refusals(tmp_path, monkeypatch):
    uri = "https://en.wikipedia.org/w/index.php?oldid=5"
    many = "\n".join(f"[[File:Pic {i}.jpg|thumb|Picture {i}]]" for i in range(10))
    monkeypatch.setattr(export.sources, "revision_wikitext", lambda u, sha: (many, "ok"))
    fetched = []

    def fetch(url, *a, tries=None, **kw):
        fetched.append(tries)
        if "Pic_0." in url:
            return b"GIF8" + b"x" * export.MEDIA_MAX_BYTES  # an animation: too large to keep
        return None  # refused (or gone)
    monkeypatch.setattr(export.sources, "fetch", fetch)
    record = {"title": "Pics", "uri": uri, "source_type": "other"}
    sections = [{"path": "Pics", "status": "ok", "text": "x", "extractor": "wikiplain/2", "doc_sha256": "abc"}]
    export.write_assets(record, sections, tmp_path / "a", media_width=320)
    found = json.loads((tmp_path / "a" / "media.json").read_text())
    assert "over 3072 KB" in found["media"][0]["error"] and not (tmp_path / "a" / "media").exists()
    # five refusals in a row, then the rest of the document is not asked for
    assert fetched == [export.MEDIA_TRIES] * (1 + export.MEDIA_GIVE_UP)
    assert found["media"][-1]["error"].startswith("skipped")
    assert record["wiki_media"]["thumbnails_saved"] == 0 and record["wiki_media"]["thumbnails_failed"] == 10
