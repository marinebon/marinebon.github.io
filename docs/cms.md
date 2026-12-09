# The content editor (`/admin/`)

A rich-text editor for the site's content, served at `https://marinebon.org/admin/`. It is
[Sveltia CMS](https://sveltiacms.app): one JavaScript bundle on a static page. There is no
server and no database. It reads and writes the same Markdown files in this repository
that everything else does, and every change arrives as a pull request.

It sits beside the issue forms; it does not replace them.

| To do this | Use |
|---|---|
| Write or revise a news post, event, tool, node, working group or method, with images placed in the text | the editor |
| Add a paper (DOI lookup fills in the rest) | the **Add a paper** issue form |
| Send something in quickly without learning a new screen | the issue forms |
| Datasets | harvested by `scripts/harvest_datasets.py`, never edited by hand |

## Who can use it

Anyone with a GitHub account.

- **A maintainer** (write access to the repo) works on the repo directly. Saving an entry
  creates a branch `cms/<collection>/<slug>` and a pull request; **Publish** merges it.
- **Anyone else** is asked, on first sign-in, to let the editor create a fork of the repo
  under their account. Their work is saved to the fork. **Send for Review** opens a pull
  request to `main`. They cannot publish, delete a published page, or touch the shared
  asset library; an image they attach to an entry travels in the same pull request.

Maintainers see contributors' pull requests on the editor's **Workflow** board, marked
*From a fork*, and can open and edit the entry there. Merging happens on GitHub.

## One-time setup (not done yet)

Until this is done the editor loads but only token sign-in works (see below), and the
on-page **Edit this page** links stay hidden.

1. **Deploy the sign-in Worker.** In the Cloudflare account that will own it, deploy
   [`sveltia/sveltia-cms-auth`](https://github.com/sveltia/sveltia-cms-auth) with the
   *Deploy to Cloudflare Workers* button in its README (or clone it and run
   `wrangler deploy`). Note the Worker URL, `https://sveltia-cms-auth.<subdomain>.workers.dev`.

2. **Register a GitHub OAuth app, owned by the `marinebon` organization.** Use an *OAuth
   app*, not a *GitHub App*: a GitHub App would have to be installed on every
   contributor's fork, so the editor's fork-and-pull-request flow does not work with one.
   Owning it in the organization means the organization's own third-party-application
   restrictions do not block it.

   <https://github.com/organizations/marinebon/settings/applications/new>

   | Field | Value |
   |---|---|
   | Application name | `MBON content editor` |
   | Homepage URL | `https://marinebon.org/admin/` |
   | Authorization callback URL | `<WORKER_URL>/callback` |

   Then **Generate a new client secret**. Keep the client ID and the secret for step 3.

3. **Configure the Worker.** Cloudflare dashboard → the Worker → Settings → Variables and
   secrets:

   | Variable | Value |
   |---|---|
   | `GITHUB_CLIENT_ID` | the OAuth app's client ID |
   | `GITHUB_CLIENT_SECRET` | the client secret (mark it **Secret**) |
   | `ALLOWED_DOMAINS` | `marinebon.org` |

   `ALLOWED_DOMAINS` stops other sites from using the Worker. To sign in from
   `hugo server` as well, use `marinebon.org, localhost, cms.netlify.com` (on localhost
   the editor announces itself as `cms.netlify.com`).

4. **Point the site at it.** In `hugo.yaml`:

   ```yaml
   params:
     cms:
       enabled: true
       auth_url: "https://sveltia-cms-auth.<subdomain>.workers.dev"
   ```

   Merge. `enabled` turns on the **Edit this page** link in the bar at the bottom of every
   editable page.

5. **Try both roles.** Sign in as yourself (maintainer path). Then sign in with a second
   GitHub account that has no access to the repo: that is the only way to see what a
   contributor sees.

### Before the Worker exists

A maintainer can already sign in at `/admin/` with **Sign In with Token**: a fine-grained
personal access token limited to this repository with *Contents* and *Pull requests* set
to read and write. Good for trying the editor; not something to ask of contributors.

## What the editor offers

Each collection's form has real fields for the front matter (title, date, summary, banner,
tags, related pages, …) and a rich-text **Body** with a raw-Markdown toggle.

- **Tags** lists every tag in use plus every value registered in `data/tags.yaml`, labelled
  `Topic: Research`. A brand-new tag value is added by a maintainer (in the file, or in
  `data/tags.yaml`) and then shows up here by itself.
- **Related pages** lists every content page.
- **Image** (toolbar) inserts a plain image; drop or paste works too. Its *Title* is shown
  as a caption. Add `#left`, `#right` or `#wide` to the end of its *Source* to place it.
- **Figure** (toolbar) is the image-with-placement block: image, alt text, placement
  (in the column, left, right, full width) and caption, written as the `fig` shortcode.
- **Insert → Callout** writes a `> [!NOTE]` box; **Insert → YouTube** embeds a video.
- Uploaded photos are stored as WebP, at most 2000 px on the long side.

All of these write the same text a person would type by hand (see *Contributing content*
in the README), so content from the editor, an issue form and a text editor is
interchangeable.

The preview pane uses the site's stylesheet, so figures, placements and callouts look
right. It does not run Hugo: the page chrome is absent and a plain image's `#left` suffix
is not shown as a float. The pull-request preview (below) is the faithful one.

## Reviewing

Every content pull request gets a preview build; the link is posted on the pull request
(see `docs/previews.md`). A first-time contributor's workflows wait for a maintainer to
click **Approve and run** on the pull request.

On the first few real edits, read the pull request's diff with care. Front-matter keys the
editor has no field for (`aliases`, `lat`, `lng`, `footprint`, `pipeline`, `guide`, …) are
documented by Sveltia as left untouched on save; the diff is where that is confirmed. YAML
quoting and key order may change on a file's first save through the editor.

## Maintaining it

| Task | Where |
|---|---|
| Add or change a field or a collection | `data/cms.yaml` (validated against the schema named on its first line) |
| Change the toolbar blocks | `static/js/cms-components.js` |
| Change how a block renders on the site | `layouts/shortcodes/fig.html`, `layouts/_default/_markup/render-*.html`, `static/css/components.css` |
| Upgrade Sveltia CMS | `params.cms.version` in `hugo.yaml`; then try `/admin/` locally |
| Turn the on-page links on or off | `params.cms.enabled` in `hugo.yaml` |

`/admin/index.json` is generated from `data/cms.yaml` by `layouts/admin/list.json`; nothing
under `static/admin/` exists. A collection must be named after the section it edits: the
**Edit this page** link and the tag list both rely on that.

### Trying it locally

```bash
# the real thing against your working copy (Chrome or Edge): open
# http://localhost:1313/admin/ and choose "Work with Local Repository"
hugo server

# no sign-in, no repository, nothing saved — for checking a config or a toolbar block
HUGO_PARAMS_CMS_BACKEND=test-repo hugo server
```

After changing `data/cms.yaml`, load `/admin/` and read the sign-in screen: Sveltia lists
configuration errors there, and warnings in the browser console.

### Checked when this was built

With the `test-repo` backend, Sveltia CMS 5.6.8: the configuration loads with no errors or
warnings; the news form shows every field; a body containing a `fig` shortcode, a
`> [!NOTE]` callout, a `youtube` shortcode and a `![alt](x.jpg#right "caption")` image
came back byte-identical after a switch to rich text and back.

Not checked, because it needs the Worker: GitHub sign-in, the fork flow for a
contributor, an image upload reaching a pull request, and a save of an existing entry.
