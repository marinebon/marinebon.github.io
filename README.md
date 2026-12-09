# MBON website (Hugo)

The [Marine Biodiversity Observation Network](https://marinebon.org) site,
built with the [Hugo](https://gohugo.io) static-site generator. Content is plain
**Markdown** with **YAML** front matter; data is **YAML**; styling comes from a
small set of **CSS tokens**. It is rendered statically and hosted on **GitHub
Pages** at `marinebon/marinebon.github.io`.

Two ways to contribute:

- **No Git needed** — open an Issue from a template, or click **Suggest an edit**
  on any page. An automated workflow turns it into a Pull Request. See
  [Contributing content](#4-contributing-content).
- **Directly** — edit Markdown/YAML and open a PR (or use **Edit on GitHub**).

---

## 1. Run it locally

You need Hugo **extended**, v0.163+ ([install guide](https://gohugo.io/installation/)).
Run from the repository root:

```bash
make preview         # production-style build + search index, served at http://localhost:8000
hugo server          # live-reloading preview at http://localhost:1313
```

`make preview` builds `public/` the way CI does (Hugo + Pagefind) and hosts it with
Python's built-in web server, so links and **search both work** — use it to check a
change before pushing. It needs Python 3 and Node/npx; override the port with
`make preview PORT=9000`. `hugo server` remains the fast loop for content, layouts,
and CSS (but not search — see below).

`hugo server` live-reloads content, layouts, and CSS — **but not search**. The search
index is a separate build step ([Pagefind](https://pagefind.app)), so `hugo server`
serves whatever index is sitting in `static/pagefind/` (a git-ignored artifact). If that
index is missing or stale, `/search/` shows nothing or **old results**. To preview search
with your latest content, rebuild the index:

```bash
./scripts/reindex.sh   # build → pagefind → copy into static/pagefind/, then hard-reload /search/
```

That's just three commands if you'd rather run them by hand:

```bash
hugo --gc --minify                                               # build ./public
npx --yes pagefind --site public                                 # index it → ./public/pagefind
rm -rf static/pagefind && cp -r public/pagefind static/pagefind  # serve it from `hugo server`
```

Re-run whenever you want `/search/` refreshed, then **hard-reload** the page (Pagefind
caches the index in the browser). `public/` and `static/pagefind/` are both git-ignored.
CI runs the same Hugo + Pagefind (with the deployed base URL) on every push — see
[Deploy](#2-deploy).

## 2. Deploy

Pushing to `main` triggers `.github/workflows/deploy.yml`, which builds with Hugo
(pinned to the `HUGO_VERSION` in that file), indexes the site with **Pagefind**,
and publishes to GitHub Pages. A merged Pull Request is a push to `main`, so
**merging publishes automatically** within a couple of minutes.

---

## 3. Architecture

### Project layout

```
hugo.yaml                # site config: menu, hero text, params (incl. github_repo)
content/                 # ← all editable content (Markdown + YAML front matter)
  _index.md              #   home (hero text lives in hugo.yaml params)
  network/*.md           #   one file per regional node (geo: USA | International; pi:/co_investigators:)
  working-groups/*.md    #   one file per working group (leads:)
  methods/*.md           #   observing methods (paired with data/methods.yaml hotspots)
  papers/*.md            #   one file per publication
  tools/*.md             #   one file per tool / data product
  news/*.md              #   one file per news post
  events/*.md            #   one file per event (date, location, presentations)
  about.md contact.md search.md
data/                    # ← structured data (YAML)
  faq.yaml               #   frequently asked questions
  methods.yaml           #   methods hotspots
  social.yaml            #   social links
  stats.yaml             #   hero stat strip
  partners.yaml          #   partner logos + blurbs
  tags.yaml              #   canonical tag registry: every facet, its filter
                         #   buttons, and display-name aliases (one source of truth)
layouts/                 # Hugo templates (HTML)
  _default/baseof.html   #   page shell (injects the on-page edit bar)
  partials/              #   header, footer, globe, cards, tag, edit-link, add-cta …
  <section>/{list,single}.html
static/
  css/styles.css         #   imports tokens/* then components.css + layout.css
  js/                    #   globe.js, methods.js, tag-filter.js (unified filter+search)
  img/<section>/         #   images referenced by front matter and Markdown
scripts/                 # Python helpers (import_papers.py, issue_to_content.py)
.github/
  ISSUE_TEMPLATE/*.yml   #   contribution issue forms
  workflows/             #   deploy.yml, content-from-issue.yml
```

### The tag system

Content relates in **three ways** — keep them apart:

1. **Content type** — *structural*. Every page lives in exactly one section
   (network, working-groups, methods, tools, data, papers, news, events); that's its
   type. It's not a tag — there's nothing to choose. Browse a type via the top nav.
2. **Tags** — *applied* labels for **filter & search**, written `facet.Value` in
   `ProperCase` (e.g. `method.Remote-Sensing`, `tool.Portal`, `place.US`, `portal.OBIS`,
   `year.2021`). The facet drives the tag color (`.tag--<facet>`) and the page filters.
3. **`related:`** — a front-matter list of **content paths** (e.g.
   `related: [/working-groups/indicators, /network/pole-to-pole-americas]`) that links a
   page to *specific* other pages. This — not a tag — is how you say "see also".

Each tag facet has one of two roles:

| Facet | Role | Used on | Values |
|-------|------|---------|--------|
| `tool` | subtype | tools | Portal, App, Infographic, Package, Protocol, Training, Workflow |
| `method` | attribute | methods, tools, papers, news, data | Remote-Sensing, Genomics, Acoustics, Tracking, Indicators, Benthic, Traditional |
| `place` | attribute | tools, news, data, network | Global, US, Americas, North-Atlantic, South-Florida, Monterey-Bay, … |
| `topic` | attribute | news, events | open-ended (Research, Partnership, Meeting, …) |
| `year` | attribute | papers | `year.<YYYY>` |
| `org` | attribute | tools, news | who **built** a tool or for whom — NOAA-IEA, NationalMarineSanctuaries, FWRI, … |
| `portal` | attribute | data, tools | whose **data** it uses / where a dataset is served — OBIS, GBIF, EDI, ERDDAP |

- `org` vs `portal`: **`org` = the developer** of a tool; **`portal` = the data source**
  (a dataset is served by a portal; a tool uses a portal's data). **OBIS is a portal, not
  an org.** Prefer a specific facet over a vague one, and don't mint a `topic.*` that
  duplicates a `method`/`place`.
- The filter + search UI (one control on Tools/Papers/Datasets and `/search/`) derives its
  tag options from the tags actually in use, so a new tag needs no wiring. `data/tags.yaml`
  supplies only display-name **aliases** (so `org.GEOBON` renders "GEO BON"), resolved by
  `layouts/partials/tag.html`; colors come from `--facet-<facet>` tokens. Both fall back
  automatically (humanized label, auto-generated color) when unregistered.

**It all interlinks at build time — nothing is hand-maintained.** On any page the tag
chips are clickable (→ the `/tags/<tag>/` collection), and a **Related across the
network** section shows: the pages you named in `related:`, plus **backlinks** (pages
that named *this* one — so a portal/node page like `tools/obis` becomes the hub of
everything pointing at it), plus a shared-tag fallback. `/tags` is one flat list of tag
facets.

### Contribution pipeline

```
Issue Form  ──►  content-from-issue.yml  ──►  scripts/issue_to_content.py  ──►  Pull Request  ──►  merge  ──►  deploy.yml
(dropdowns,      (resolve type, parse with     (build Markdown, map tags,        (maintainer        (push to       (Hugo + Pagefind
 image drag)      github-issue-parser)          import images, DOI→Crossref)      review)            main)          → GitHub Pages)
```

---

## 4. Contributing content

*No Git, YAML, or Markdown-file knowledge required.*

### Add something new

1. Go to the repo's **Issues → New issue** (or the **“+ Add …”** button on the
   News, Events, Tools, or Papers pages).
2. Pick a form — **Add a News post / Event / Paper / Tool**.
3. Fill in the fields. Choose **tags from the dropdowns** (no need to know the
   `facet.Value` codes) and **drag-and-drop images** into the image field, or
   straight into the body text where they should appear.
   - **Papers:** paste a **DOI** and leave the rest blank — title, authors, year,
     journal, and abstract are fetched automatically.
4. Submit. A workflow drafts the page (importing your images) and opens a Pull
   Request, then links it back on your issue with a count of the images it
   imported. A maintainer reviews and merges.

Basic Markdown for the body fields: `**bold**`, `*italic*`,
`[link](https://example.org)`, `## Subheading`, and `- ` for bullet lists.

Three things go beyond basic Markdown, and work the same in an issue form, in a
content file, and in the CMS:

| To get | Write |
|---|---|
| an image beside the text | `![Divers](img/news/x.jpg#left)` or `#right` |
| an image across the column | `![Divers](img/news/x.jpg#wide)` |
| a caption under an image | `![Divers](img/news/x.jpg "Photo: A. Diver")` |
| a callout box | `> [!NOTE]` on one line, then `> your text` (also `TIP`, `IMPORTANT`, `WARNING`, `CAUTION`) |

In an issue form the image link is the one GitHub inserts when you drag a file
in: add the `#left` / caption to it. If GitHub inserted an `<img … />` tag
instead, add `align="left"` (and `title="caption"`) inside the tag.

### Write in the content editor

`https://marinebon.org/admin/` is a rich-text editor for news, events, tools, network
nodes, working groups and methods: a form for the page's details, a toolbar for the
body, images dropped where they belong, and buttons for a placed **Figure**, a
**Callout** and a **YouTube** video. Sign in with GitHub. Without write access your
work is saved to your own fork and **Send for Review** opens the pull request; a
maintainer merges it. Papers still go through the **Add a paper** form. Setup,
day-to-day use and maintenance are in [`docs/cms.md`](docs/cms.md).

### Edit an existing page

On any content page, use the bar at the bottom:

- **Edit this page** — opens the page in the content editor (shown once the
  editor's sign-in is set up; see `docs/cms.md`).
- **✏️ Suggest an edit** — opens an issue pre-filled with the page's location;
  describe the change in plain language (or paste a full replacement inside a
  ```` ```markdown ```` block to have it applied automatically).
- **Edit on GitHub** — opens the file in GitHub's web editor; saving creates the
  Pull Request for you (best for quick text fixes).

---

## 5. For maintainers

### Reviewing generated Pull Requests

Each contribution PR adds one file under `content/<section>/` (plus any image
under `static/img/<section>/`). Check the front matter, the mapped `tags`, and
the image, then **merge to publish**. Edit the PR branch directly if small tweaks
are needed. Editing the originating issue re-runs the workflow and updates the
same PR (the branch name is stable: `content/<type>-issue-<n>`). To rebuild a PR
without touching the issue, run **Actions → Content from issue → Run workflow**
with the issue number. The PR body and the bot's comment say how many images were
imported (`Imported 3 of 3 images.`); a ⚠️ there means one could not be downloaded.

### Pull-request previews

Each pull request, whether it comes from an issue form, the content editor or a
branch, is built and published at its own address
(`https://pr-<number>.marinebon-preview.pages.dev`). The link, with direct links to the
pages the pull request touches, is posted as a comment on the pull request and on the
issue it came from, and is removed when the pull request closes. Rebuild one by hand
with Actions → **Preview build** → Run workflow. Setup (a free Cloudflare Pages project
and two repository secrets) and what to watch for are in
[`docs/previews.md`](docs/previews.md); until that is done the workflows run and do
nothing.

### Running the scripts by hand

```bash
# Bulk-import publications from a Hugo-Academic source tree, regenerating
# content/papers/*.md:
python3 scripts/import_papers.py

# Build a single content file from issue-form JSON (what the workflow runs):
ISSUE_JSON='{"title":"…","summary":"…","body":"…","tags_topic":"Research"}' \
  CONTENT_TYPE=news ISSUE_NUMBER=0 python3 scripts/issue_to_content.py

# Unit tests for the issue-form importer (no network; CI runs them on every
# change under scripts/):
python3 -m unittest discover -s scripts/tests
```
All use only `pyyaml` and the standard library.

### Adding a new tag value to the dropdowns

Two places must agree:

1. Add the value to the right facet in `data/tags.yaml` — under `values` to give it
   a filter button, or under `aliases` for a display-name-only label.
2. Add the matching human label to the dropdown `options:` in the corresponding
   `.github/ISSUE_TEMPLATE/add-*.yml` form.

If a label doesn't kebab-case cleanly to its `Value` (e.g. *GEO BON* → `GEOBON`,
*National Marine Sanctuaries* → `NationalMarineSanctuaries`), add it to
`TAG_ALIASES` in `scripts/issue_to_content.py`.

### Conventions & gotchas

- **`url:` is reserved** by Hugo as a permalink and rejects external URLs — papers
  use `paper_url:` and events use `event_url:`.
- **Upcoming events** rely on `buildFuture: true` in `hugo.yaml` (future-dated
  content is otherwise skipped). Events split into Upcoming vs Past by `date`.
- **Labels** `content:news|event|paper|tool|edit` are applied by the issue forms
  and key the workflow; GitHub creates them on first use.
- Front-matter images are paths relative to `static/`, e.g.
  `banner: img/news/my-post.jpg`.

---

## 6. Edit data & styling (no templates)

- **`data/stats.yaml`** — hero figures. **`data/partners.yaml`** — partner logos +
  descriptions (drop a logo in `static/img/partners/`). **`data/methods.yaml`** —
  the interactive methods illustration hotspots. **`data/social.yaml`** — social links.
- Top-nav, hero headline/lead, and `github_repo` live in **`hugo.yaml`**.
- All CSS is in `static/css/`, linked as `styles.css`, which imports the design
  tokens (`tokens/colors.css`, `typography.css`, `spacing.css`, `fonts.css`,
  `base.css`) then `components.css` (buttons, tags, cards) and `layout.css` (page
  chrome). Change a brand color or the `--facet-*` tag colors in one place.

---

## 7. The network globe

`static/js/globe.js` renders the rotating globe on the home and network pages from
the node data emitted by `layouts/partials/globe.html` — so **adding a
`content/network/*.md` file with `lat`/`lng` adds its globe node automatically**.
d3 + world-atlas load from a CDN at runtime; the globe degrades gracefully offline.

---

Markdown allows raw HTML (e.g. `<iframe>` embeds); `unsafe: true` is set in
`hugo.yaml`. Icons use **Font Awesome 6** (CDN, in `layouts/partials/head.html`).

---

## 8. Feedback widget

A **Send feedback** button in the footer colophon (and a link in the footer's About column) opens a dialog on
every page: a note, an optional email ("optional, so we can reply; not published"), and a screenshot of the
current view that the visitor can annotate (arrow, rectangle, text, in three colours) or retake. Code:
`static/js/feedback.js`, `static/css/feedback.css` (site tokens), and the vendored
[html-to-image](https://github.com/bubkoo/html-to-image) 1.11.13 in `static/js/lib/` (MIT, loaded on first use,
no CDN). It is the dialog from calcofi.io, ported; the button is in `layouts/partials/footer.html` and the script
is loaded from `layouts/_default/baseof.html`.

- **Endpoint**: the site's own Google Apps Script, `scripts/feedback.gs`, bound to the Sheet "marinebon.org
  feedback"; its `/exec` URL is the repo's Actions variable `VITE_FEEDBACK_URL`, which `deploy.yml` passes to
  Hugo as `HUGO_FEEDBACK_URL` and `footer.html` writes into the button (`params.feedback_url` in `hugo.yaml`
  wins when set; it is left empty). `feedback_repo` is `marinebon/marinebon.github.io`; the payload's `app`
  is `marinebon-org`, which the script's `APPS` map turns into that repo. Deployment, Sheet layout, token,
  recipients and troubleshooting: **`docs/feedback.md`** (this repo; it no longer depends on the Ocean
  Metrics repos it was copied from on 2026-10-12).
- **With no endpoint** the dialog says so and offers only **Open as GitHub issue myself**, a prefilled issue in
  `feedback_repo` with the screenshot copied to the clipboard.
- **Only the script's JSON receipt counts as sent**; an HTML page (Google's error or sign-in page) or the
  honeypot receipt is shown as "Not sent" with the issue fallback.
- **Test an endpoint without editing config:** in the browser console run
  `localStorage['marinebon-org.feedback_url'] = 'https://script.google.com/macros/s/.../exec'`, reload, send a
  report; `localStorage.removeItem('marinebon-org.feedback_url')` undoes it. The payload's `website` key is
  always empty: the dialog has no honeypot input (Chrome autofill filled it with the email and the script
  dropped the send as spam), so email autofill is welcome.
- **What is sent:** the text, the optional email, the page URL, viewport, theme, user-agent and the screenshot.
  The email is never part of the public issue.

