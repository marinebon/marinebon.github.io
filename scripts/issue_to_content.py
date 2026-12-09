#!/usr/bin/env python3
"""
Turn a parsed GitHub Issue Form into a Hugo content file (+ imported images),
and emit outputs for the calling workflow.

Reads (env):
  ISSUE_JSON    JSON string of issue-form fields keyed by field id
                (from stefanbuck/github-issue-parser, with template-path set)
  CONTENT_TYPE  one of: news | event | paper | tool | edit
  ISSUE_NUMBER  the originating issue number
  GITHUB_OUTPUT (optional) path to append key=value workflow outputs

Writes the content file under content/<section>/ and any dragged-in images
under static/img/<section>/, then prints/emits: made_change, file, branch,
pr_title, section, slug, content_path, images_found, images_saved,
images_failed, image_note.

Images may be dragged into the banner/image field *or* placed inline in the
body: each GitHub attachment is downloaded and its reference rewritten in place
to the local path, so a picture stays beside the text the author put it with.

Tests: python3 -m unittest discover -s scripts/tests

Run locally for a dry test:
  ISSUE_JSON='{"title":"Test","summary":"x","body":"hi","tags_topic":"Research"}' \
  CONTENT_TYPE=news ISSUE_NUMBER=0 python3 scripts/issue_to_content.py

Shares the ProperCase tag + METHOD_RULES conventions with import_papers.py.
"""
import os, re, sys, json, html, datetime
import urllib.request, urllib.parse
import yaml

NO_RESPONSE = "_No response_"

# ── field helpers ─────────────────────────────────────────────────────────────
def clean(v) -> str:
    if v is None:
        return ""
    v = str(v).strip()
    return "" if v == NO_RESPONSE else v

def multi(v) -> list:
    """A multi-select dropdown value -> list of selected labels."""
    v = clean(v)
    return [x.strip() for x in v.split(",") if x.strip()] if v else []

# ── tag mapping (friendly label -> facet.Value, ProperCase) ───────────────────
# Aliases for labels that don't kebab-case trivially to their canonical value.
TAG_ALIASES = {
    "United States": "US",
    "GEO BON": "GEOBON",
    "National Marine Sanctuaries": "NationalMarineSanctuaries",
    "NOAA IEA": "NOAA-IEA",
    "AIR Centre": "AIR-Centre",
}

def to_value(label: str) -> str:
    label = label.strip()
    if label in TAG_ALIASES:
        return TAG_ALIASES[label]
    v = label.replace(" ", "-")
    v = re.sub(r"[.'’]", "", v)   # drop periods and apostrophes
    return v

def tag(facet: str, label: str) -> str:
    return f"{facet}.{to_value(label)}"

def collect_tags(data: dict, facets: list) -> list:
    """facets: [(field_id, facet_name), ...]; also folds in free-text tags_other."""
    tags = []
    for fid, facet in facets:
        for label in multi(data.get(fid)):
            tags.append(tag(facet, label))
    other = clean(data.get("tags_other"))
    if other:
        for t in re.split(r"[,\n]", other):
            t = t.strip()
            if t and "." in t:
                tags.append(t)
    seen, out = set(), []
    for t in tags:
        if t not in seen:
            seen.add(t); out.append(t)
    return out

def collect_related(data: dict) -> list:
    """Parse the optional `related` field (comma/newline-separated content-page
       paths like /working-groups/indicators) into a clean, deduped list."""
    out = []
    for p in re.split(r"[,\n]", clean(data.get("related")) or ""):
        p = p.strip()
        if p.startswith("/"):
            out.append(p.rstrip("/"))
    return dedup(out)

# ── method auto-tagging (mirrors scripts/import_papers.py) ─────────────────────
METHOD_RULES = [
    ("method.Genomics",       r"edna|e\.dna|metabarcode|metagenom|genomic|\bDNA\b"),
    ("method.Remote-Sensing", r"remote.sens|satellite|seascape|imagery|spectral|ocean.color"),
    ("method.Acoustics",      r"acoustic|soundscape|passive.acoustic|bioacous"),
    ("method.Tracking",       r"\btrack|telemetry|\btag\b|tagging|biotrack"),
    ("method.Indicators",     r"\bindicator|\beov\b|\bebv\b|essential.ocean|essential.biodiv"),
    ("method.Benthic",        r"benthic|intertidal|rocky.shore|sandy.beach|photo.?quadrat|quadrat"),
    ("method.Traditional",    r"trawl|visual.survey|transect|traditional.survey"),
]

def auto_method_tags(text: str) -> list:
    out = []
    for tagname, pat in METHOD_RULES:
        if re.search(pat, text, re.I):
            out.append(tagname)
    return out

# ── slug + serialization ──────────────────────────────────────────────────────
def slugify(s: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
    return s[:80] or "untitled"

def dedup(seq):
    seen, out = set(), []
    for x in seq:
        if x not in seen:
            seen.add(x); out.append(x)
    return out

def dump_md(fm: dict, body: str) -> str:
    front = yaml.dump(fm, allow_unicode=True, default_flow_style=False, sort_keys=False)
    body = (body or "").strip()
    return "---\n" + front + "---\n" + (f"\n{body}\n" if body else "")

# ── image import ──────────────────────────────────────────────────────────────
# github writes a dragged image as markdown `![alt](url)` or — for large or resized
# images — as html `<img width=… alt=… src="url" />` (issue #17), so accept both, plus a
# bare attachment url. an optional presentation hint rides along: `#left`, `#right` or
# `#wide` on a markdown url, or `align="left"` on an <img> (which github also previews).
ATTACH_RE   = (r"https?://(?:(?:private-)?user-images\.githubusercontent\.com"
               r"|github\.com/user-attachments/(?:assets|files))/[^\s)\"'<>]+")
MD_IMG_RE   = re.compile(r'!\[(?P<alt>[^\]]*)\]\(\s*<?(?P<url>[^)\s>]+)>?(?:\s+"(?P<title>[^"]*)")?\s*\)')
HTML_IMG_RE = re.compile(r"<img\b[^>]*>", re.I)
ATTR_RE     = re.compile(r"""([a-zA-Z-]+)\s*=\s*(?:"([^"]*)"|'([^']*)')""")
BARE_RE     = re.compile(ATTACH_RE)
ALIGNS      = ("left", "right", "wide")
MIME_EXT    = {
    "image/jpeg": ".jpg", "image/png": ".png", "image/gif": ".gif",
    "image/webp": ".webp", "image/svg+xml": ".svg",
}
IMG_EXTS    = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg")
# alt text github fills in by itself (a file name, "image", a bare number) describes nothing
JUNK_ALT_RE = re.compile(r"^(image|img|screenshot[\w\s.:-]*|\d[\d\s._-]*|.*\.(png|jpe?g|gif|webp|svg|heic))$", re.I)

def is_attachment(url: str) -> bool:
    return re.fullmatch(ATTACH_RE, url) is not None

def split_align(url: str):
    """'x.jpg#left' -> ('x.jpg', 'left'); any other fragment stays on the url."""
    base, sep, frag = url.rpartition("#")
    if sep and frag.lower() in ALIGNS:
        return base, frag.lower()
    return url, ""

def find_images(text: str) -> list:
    """Every image reference in a form field, in document order, as dicts
       {start, end, url, alt, title, align}; start/end span the whole reference."""
    text, found = text or "", []
    for m in MD_IMG_RE.finditer(text):
        url, align = split_align(m["url"])
        found.append({"start": m.start(), "end": m.end(), "url": url,
                      "alt": m["alt"], "title": m["title"] or "", "align": align})
    for m in HTML_IMG_RE.finditer(text):
        a = {k.lower(): html.unescape(v1 or v2) for k, v1, v2 in ATTR_RE.findall(m.group(0))}
        if not a.get("src"):
            continue
        url, align = split_align(a["src"])
        if a.get("align", "").lower() in ALIGNS:
            align = a["align"].lower()
        found.append({"start": m.start(), "end": m.end(), "url": url,
                      "alt": a.get("alt", ""), "title": a.get("title", ""), "align": align})
    spans = [(f["start"], f["end"]) for f in found]
    for m in BARE_RE.finditer(text):
        if not any(s <= m.start() < e for s, e in spans):
            found.append({"start": m.start(), "end": m.end(), "url": m.group(0),
                          "alt": "", "title": "", "align": ""})
    return sorted(found, key=lambda f: f["start"])

def http_fetch(url: str):
    """Download a url -> (bytes, content_type, final_url). Attachments on a public repo
       need no token: github redirects to a short-lived signed file url."""
    req = urllib.request.Request(url, headers={"User-Agent": "mbon-content-bot"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read(), r.headers.get_content_type(), r.geturl()

def image_ext(content_type: str, final_url: str, url: str) -> str:
    """Pick the file extension from the response, not the link: an attachment url has
       none, so guessing from it saved every jpeg as .png."""
    if content_type in MIME_EXT:
        return MIME_EXT[content_type]
    for u in (final_url, url):
        ext = os.path.splitext(urllib.parse.urlparse(u or "").path)[1].lower()
        if ext in IMG_EXTS:
            return ".jpg" if ext == ".jpeg" else ext
    return ""

class ImageImporter:
    """Downloads one entry's images into static/img/<section>/ as <slug>.<ext>,
       <slug>-2.<ext>, … in the order they are imported, and keeps score for the report."""
    def __init__(self, dest_dir: str, slug: str, fetch=None):
        self.dest_dir = dest_dir
        self.slug     = slug
        self.fetch    = fetch or http_fetch
        self.saved    = []   # site paths relative to static/, e.g. img/news/x.jpg
        self.failed   = []   # (url, reason)
        self._by_url  = {}

    def save(self, url: str) -> str:
        """Download one image; returns its site path, or '' if it could not be imported.
           The same url is only downloaded once."""
        if url in self._by_url:
            return self._by_url[url]
        try:
            data, ctype, final = self.fetch(url)
            ext = image_ext(ctype, final, url)
            if not ext:
                raise ValueError(f"not an image ({ctype or 'unknown type'})")
            n    = len(self.saved) + 1
            name = f"{self.slug}{ext}" if n == 1 else f"{self.slug}-{n}{ext}"
            os.makedirs(self.dest_dir, exist_ok=True)
            with open(os.path.join(self.dest_dir, name), "wb") as f:
                f.write(data)
            path = f"{self.dest_dir.removeprefix('static/')}/{name}"
            self.saved.append(path)
            self._by_url[url] = path
            return path
        except Exception as e:  # noqa: BLE001 — a missing image is reported, not fatal
            print(f"warn: image download failed for {url}: {e}", file=sys.stderr)
            self.failed.append((url, str(e)))
            self._by_url[url] = ""
            return ""

    @property
    def found(self) -> int:
        return len(self.saved) + len(self.failed)

    def note(self) -> str:
        """One line for the bot's comment, so a lost image is never silent."""
        if not self.found:
            return ""
        s = "" if self.found == 1 else "s"
        if not self.failed:
            return f"Imported {len(self.saved)} of {self.found} image{s}."
        urls = ", ".join(u for u, _ in self.failed)
        return (f"⚠️ Imported {len(self.saved)} of {self.found} image{s}; "
                f"could not download: {urls}")

def md_image(path: str, alt: str = "", title: str = "", align: str = "") -> str:
    """A body image in the site's own convention: /img/<section>/<file>[#align] ["caption"]."""
    alt   = "" if JUNK_ALT_RE.match(alt.strip()) else alt.strip().replace("]", ")")
    dest  = f"/{path}" + (f"#{align}" if align else "")
    title = title.strip().replace('"', "'")
    return f"![{alt}]({dest}" + (f' "{title}"' if title else "") + ")"

def import_field_images(field: str, imp: ImageImporter) -> list:
    """Import every image in an image-only field (banner / screenshot), whatever its
       host; returns [(site_path, image_dict), …] for the ones that landed."""
    out = []
    for im in find_images(clean(field)):
        path = imp.save(im["url"])
        if path:
            out.append((path, im))
    return out

def localize_images(body: str, imp: ImageImporter) -> str:
    """Rewrite each GitHub attachment in the body to its imported local path, in place.
       Other remote images and already-local paths are left exactly as written; so is an
       attachment that failed to download (it still shows, and the report flags it)."""
    body, out, pos = body or "", [], 0
    for im in find_images(body):
        if not is_attachment(im["url"]):
            continue
        path = imp.save(im["url"])
        if not path:
            continue
        out.append(body[pos:im["start"]])
        out.append(md_image(path, im["alt"], im["title"], im["align"]))
        pos = im["end"]
    out.append(body[pos:])
    return "".join(out)

def first_local_image(body: str) -> str:
    """Site path (no leading slash, no #align) of the first local image in a body."""
    for im in find_images(body):
        if im["url"].startswith("/img/"):
            return im["url"].lstrip("/")
    return ""

def body_with_images(d: dict, imp: ImageImporter, lead_key: str, fm: dict) -> str:
    """Shared image handling for an entry: the image field's first picture becomes the
       front-matter lead (banner/image), its extra pictures are appended to the body
       instead of dropped, and body attachments are imported where they stand. With no
       lead image supplied, the first body picture doubles as the lead."""
    lead   = import_field_images(d.get("image"), imp)
    body   = localize_images(clean(d.get("body")), imp)
    extras = [md_image(p, im["alt"], im["title"], im["align"]) for p, im in lead[1:]]
    if extras:
        body = "\n\n".join([body] + extras).strip()
    lead_path = lead[0][0] if lead else first_local_image(body)
    if lead_path:
        fm[lead_key] = lead_path
    return body

# ── summary fallback ──────────────────────────────────────────────────────────
PLACEHOLDER_RE = re.compile(r"^(n\s*/?\s*a|none|nil|tbd|todo|[-–—.?\s]*)$", re.I)

def plain_text(md: str) -> str:
    """Markdown -> one line of plain text (enough for a card summary)."""
    t = MD_IMG_RE.sub("", md or "")
    t = HTML_IMG_RE.sub("", t)
    t = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", t)          # links -> their text
    t = re.sub(r"<[^>]+>", "", t)                           # stray html
    t = re.sub(r"^\s{0,3}(#{1,6}|>|[-*+]|\d+\.)\s+", "", t, flags=re.M)
    t = re.sub(r"[*_`]+", "", t)
    return re.sub(r"\s+", " ", t).strip()

def summarize(summary: str, body: str, limit: int = 220) -> str:
    """The author's summary, unless it is a placeholder ('n/a', '-', blank): then the
       opening sentence(s) of the body, cut at a sentence or word boundary."""
    summary = clean(summary)
    if not PLACEHOLDER_RE.match(summary):
        return summary
    text = plain_text(body)
    if len(text) <= limit:
        return text
    cut = text[:limit]
    end = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
    if end >= 60:
        return cut[:end + 1]
    return cut[:cut.rfind(" ")].rstrip(",;:") + "…"

# ── Crossref (DOI auto-fill for papers) ───────────────────────────────────────
def crossref(doi: str) -> dict:
    doi = doi.strip().removeprefix("https://doi.org/").removeprefix("doi:").strip()
    url = f"https://api.crossref.org/works/{urllib.parse.quote(doi)}"
    req = urllib.request.Request(
        url, headers={"User-Agent": "mbon-content-bot (mailto:info@marinebon.org)"}
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)["message"]

# ── builders (return: section, slug, front-matter dict, body) ─────────────────
def build_news(d):
    title = clean(d.get("title"))
    date = clean(d.get("date")) or datetime.date.today().isoformat()
    slug = slugify(title)
    fm = {"title": title, "date": date}
    imp = ImageImporter("static/img/news", slug)
    body = body_with_images(d, imp, "banner", fm)
    fm["summary"] = summarize(d.get("summary"), body)
    fm["tags"] = collect_tags(d, [
        ("tags_topic", "topic"), ("tags_method", "method"),
        ("tags_place", "place"), ("tags_org", "org"),
    ])
    if collect_related(d):
        fm["related"] = collect_related(d)
    return "news", slug, fm, body, imp

def build_event(d):
    title = clean(d.get("title"))
    date = clean(d.get("date")) or datetime.date.today().isoformat()
    slug = slugify(f"{title}-{date[:4]}")
    fm = {"title": title, "date": date}
    for key in ("end_date", "location", "event_url"):
        if clean(d.get(key)):
            fm[key] = clean(d.get(key))
    imp = ImageImporter("static/img/events", slug)
    body = localize_images(clean(d.get("body")), imp)   # events have no banner field
    fm["summary"] = summarize(d.get("summary"), body)
    fm["tags"] = collect_tags(d, [("tags_topic", "topic"), ("tags_method", "method")])
    if collect_related(d):
        fm["related"] = collect_related(d)
    return "events", slug, fm, body, imp

def build_paper(d):
    doi = clean(d.get("doi"))
    title = clean(d.get("title"))
    authors = [a.strip() for a in clean(d.get("authors")).split(",") if a.strip()]
    year = clean(d.get("year"))
    journal = clean(d.get("journal"))
    abstract = clean(d.get("abstract"))
    paper_url = clean(d.get("paper_url"))
    if doi:
        try:
            m = crossref(doi)
            if not title:
                title = " ".join(m.get("title", []) or []).strip()
            if not authors:
                authors = [
                    " ".join(p for p in [a.get("family", ""), a.get("given", "")] if p).strip()
                    for a in m.get("author", [])
                ]
                authors = [a for a in authors if a]
            if not year:
                parts = (m.get("issued", {}) or {}).get("date-parts", [[None]])
                if parts and parts[0] and parts[0][0]:
                    year = str(parts[0][0])
            if not journal:
                ct = m.get("container-title", []) or []
                journal = ct[0] if ct else ""
            if not abstract and m.get("abstract"):
                abstract = re.sub(r"<[^>]+>", "", m["abstract"]).strip()
            if not paper_url:
                paper_url = f"https://doi.org/{doi}"
        except Exception as e:  # noqa: BLE001
            print(f"warn: Crossref lookup failed for {doi}: {e}", file=sys.stderr)

    fm = {"title": title}
    if authors:
        fm["authors"] = authors
    if year:
        fm["date"] = f"{year}-01-01"
        fm["year"] = int(year) if year.isdigit() else year
    if journal:
        fm["journal"] = journal
    if doi:
        fm["doi"] = doi.removeprefix("https://doi.org/").removeprefix("doi:").strip()
    if paper_url:
        fm["paper_url"] = paper_url
    if abstract:
        fm["abstract"] = abstract
    tags = []  # content type is structural (the papers section), not a tag
    tags += [tag("method", l) for l in multi(d.get("tags_method"))]
    tags += auto_method_tags(f"{title} {abstract}")
    if year:
        tags.append(f"year.{year}")
    fm["tags"] = dedup(tags)
    if collect_related(d):
        fm["related"] = collect_related(d)

    base = ""
    if authors:
        base = authors[0].split()[0] if authors[0] else ""
    slug = slugify(f"{base}-{year}" if base and year else title)
    return "papers", slug, fm, "", None

def build_tool(d):
    title = clean(d.get("title"))
    slug = slugify(title)
    fm = {"title": title}
    imp = ImageImporter("static/img/tools", slug)   # where the tool images already live
    body = body_with_images(d, imp, "image", fm)
    fm["summary"] = summarize(d.get("summary"), body)
    links = []
    for i, line in enumerate(clean(d.get("links")).splitlines()):
        line = line.strip()
        if "|" in line:
            label, url = line.split("|", 1)
            link = {"label": label.strip(), "url": url.strip()}
            if not links:
                link["primary"] = True
            links.append(link)
    if links:
        fm["links"] = links
    fm["tags"] = collect_tags(d, [
        ("tags_tool", "tool"), ("tags_place", "place"),
        ("tags_org", "org"), ("tags_method", "method"),
    ])
    if collect_related(d):
        fm["related"] = collect_related(d)
    fm["weight"] = 99  # new tools sort last until a maintainer assigns a weight
    return "tools", slug, fm, body, imp

# ── edit path ─────────────────────────────────────────────────────────────────
def apply_edit(d):
    """Apply a full-content replacement when the contributor pasted a fenced
       ```markdown block```. Returns (made_change, content_path)."""
    content_path = clean(d.get("content_path"))
    changes = clean(d.get("changes"))
    blocks = re.findall(r"```(?:markdown|md)?\s*\n(.*?)```", changes, re.S)
    if content_path and blocks:
        target = os.path.join("content", content_path)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "w", encoding="utf-8") as f:
            f.write(blocks[-1].strip() + "\n")
        return True, content_path
    return False, content_path

# ── main ──────────────────────────────────────────────────────────────────────
def emit(out: dict):
    for k, v in out.items():
        print(f"{k}={v}")
    gh = os.environ.get("GITHUB_OUTPUT")
    if gh:
        with open(gh, "a", encoding="utf-8") as f:
            for k, v in out.items():
                f.write(f"{k}={v}\n")

def main():
    data = json.loads(os.environ.get("ISSUE_JSON") or "{}")
    ctype = os.environ.get("CONTENT_TYPE", "").strip()
    issue = os.environ.get("ISSUE_NUMBER", "0").strip()
    out = {}

    if ctype == "edit":
        made, path = apply_edit(data)
        out["made_change"] = "true" if made else "false"
        out["content_path"] = path
        out["file"] = os.path.join("content", path) if (made and path) else ""
        out["branch"] = f"content/edit-issue-{issue}"
        out["pr_title"] = f"Edit: {path or 'content'} (#{issue})"
        emit(out)
        return

    builders = {"news": build_news, "event": build_event,
                "paper": build_paper, "tool": build_tool}
    if ctype not in builders:
        out["made_change"] = "false"
        emit(out)
        print(f"error: unknown CONTENT_TYPE {ctype!r}", file=sys.stderr)
        sys.exit(1)

    section, slug, fm, body, imp = builders[ctype](data)
    if not fm.get("title"):
        out["made_change"] = "false"
        emit(out)
        print("error: missing title", file=sys.stderr)
        sys.exit(1)

    path = f"content/{section}/{slug}.md"
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(dump_md(fm, body))

    out["made_change"] = "true"
    out["section"] = section
    out["slug"] = slug
    out["file"] = path
    out["branch"] = f"content/{ctype}-issue-{issue}"
    out["pr_title"] = f"Add {ctype}: {fm['title']} (#{issue})"
    out["images_found"]  = imp.found if imp else 0
    out["images_saved"]  = len(imp.saved) if imp else 0
    out["images_failed"] = len(imp.failed) if imp else 0
    out["image_note"]    = imp.note() if imp else ""
    emit(out)

if __name__ == "__main__":
    main()
