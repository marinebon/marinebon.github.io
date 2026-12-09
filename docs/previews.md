# Pull-request previews

Every pull request gets a working copy of the whole site at its own address,
`https://pr-<number>.<project>.pages.dev`, so a reviewer (and the person who sent the
content) sees the page as it will be published before anything is merged. The link is
posted:

- as a comment on the pull request, with direct links to the pages it adds or changes;
- on the issue, when the pull request was generated from an issue form;
- as a **Deploy preview** commit status, which the content editor reads to offer
  **View Preview** on an entry.

The live site stays on GitHub Pages. The preview host only ever holds previews.

## How it works

```
pull request (or "Content from issue")
   └─ Preview build      builds the site, uploads it as an artifact     no secrets
        └─ Preview deploy   uploads the artifact to Cloudflare Pages    holds the token
             └─ comment + commit status
pull request closed
   └─ Preview deploy / remove    deletes that pull request's deployments
```

Two workflows, on purpose. `preview-build.yml` runs the pull request's own code, which
for a contribution from the content editor is a stranger's fork; it gets a read-only token
and no secrets. `preview-deploy.yml` holds the Cloudflare token and never checks out or
runs anything from the pull request. It takes the built files, deletes the few that
Cloudflare Pages would execute or route by (`_worker.js`, `_routes.json`, `_redirects`,
`functions/`), writes a `_headers` file that tells search engines not to index the
preview, and uploads the rest. Which pull request a build belongs to is worked out from
the event (the fork, branch and commit the run came from), never from the artifact.

A pull request opened by "Content from issue" is opened with the workflow's own token,
and GitHub starts no pull-request workflows for those. So that workflow asks for the
preview itself as its last step.

## One-time setup (not done yet)

Until the two secrets exist, both workflows run and "Preview deploy" stops at its first
step with a notice. Nothing fails.

1. **Create the Pages project.** Cloudflare dashboard → Workers & Pages → Create →
   Pages → *Upload assets* (direct upload, not "Connect to Git"), name
   `marinebon-preview`. Or, with Wrangler signed in:

   ```bash
   npx wrangler pages project create marinebon-preview --production-branch main
   ```

   Nothing is ever deployed to its `main`, so `marinebon-preview.pages.dev` itself stays
   empty; only the `pr-<n>` addresses are used.

2. **Create an API token.** Cloudflare dashboard → My Profile → API Tokens → Create
   Token → Custom token, with the single permission **Account / Cloudflare Pages / Edit**,
   limited to the one account.

3. **Add them to the repository.** GitHub → Settings → Secrets and variables → Actions:

   | Kind | Name | Value |
   |---|---|---|
   | Secret | `CLOUDFLARE_API_TOKEN` | the token from step 2 |
   | Secret | `CLOUDFLARE_ACCOUNT_ID` | the account ID (Workers & Pages overview, right column) |
   | Variable | `PREVIEW_PROJECT` | only if the project is not named `marinebon-preview` |

4. **Try it.** Actions → **Preview build** → Run workflow → an open pull request's
   number. A minute or two later the pull request has a comment with the link.

Cost: none on Cloudflare's free plan. Its limits are 20,000 files per deployment (the
site has about 2,900) and 25 MiB per file; the monthly build quota does not apply to
direct uploads.

## Reviewing with it

- A contributor's **first** pull request from a fork waits for a maintainer to click
  **Approve and run** before any workflow starts. That click is the gate on what gets
  built and put on the preview host; look at the diff first.
- The comment is rewritten in place each time the pull request changes.
- A red **Preview build** check with a preview link still posted means the site built
  and a link in it is broken; the comment says so and links to the run.
- The preview is built with the pull request merged into `main` (or, for a manual run,
  from the pull request's head).
- Sign-in to `/admin/` does not work on a preview address; the editor lives on the
  real site.

## Not yet exercised

These workflows were written and checked without Cloudflare credentials. The build half
was run locally (`hugo --baseURL "/"`, Pagefind, link check: clean) and the pull-request
lookup, changed-page links and title parsing were dry-run against this repository's pull
requests. Still to be confirmed on the first real runs:

- the upload itself, and that the address comes back as `pr-<n>.<project>.pages.dev`;
- the **remove** job: it lists the project's preview deployments through the Cloudflare
  API and deletes those whose branch is `pr-<n>`; the field it filters on
  (`deployment_trigger.metadata.branch`) is from memory of the API, not from a run;
- a fork's pull request end to end (needs a second GitHub account);
- that the content editor picks up the **Deploy preview** status for a contributor
  working in a fork (it may look for it in the fork, where there is none; maintainers'
  entries are in this repository and are not affected).

Cloudflare keeps the 100 most recent deployments and drops older ones after 30 days, so
a failed removal is tidied up eventually, but a rejected submission's preview should not
wait that long: if **remove** fails, delete the deployment in the Cloudflare dashboard
and fix the job.
