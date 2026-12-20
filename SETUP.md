# The Cellarium: Obsidian + GitHub Pages + Pages CMS

One GitHub repo holds your vault as plain Markdown files.

- **You** edit in Obsidian and sync with git.
- **Your brother** adds recipes through a Pages CMS form in the browser.
- **Everyone else** reads the published site (built by Quartz, hosted on GitHub Pages).

Every save, from either side, is a git commit, and every commit rebuilds the site.
The repo contains only your notes and a few config files. It does not contain
Quartz: a GitHub Action fetches Quartz and builds the site each time.

## What is in this folder

| File | What it does |
|---|---|
| `.github/workflows/deploy.yml` | Builds and publishes the site on every push to `main` |
| `quartz.config.yaml` | Site title, and which folders to keep off the site |
| `.pages.yml` | The Pages CMS forms (Beer, Cider, Mead, Wine) |
| `.gitignore` | Keeps Obsidian plugin files out of the repo |
| `content/` | Your vault. Home page plus the four drink folders |

## First build

1. On GitHub, create a new **public** repository (for example `cellarium`).
   A free account needs a public repo for GitHub Pages.
   Use the default branch name `main`. Do not add a README.
2. Put every file from this folder into the repo, keeping the folder structure
   (including the hidden `.github` and `.pages.yml`).
3. In the repo: **Settings > Pages > Source: GitHub Actions**.
4. Open the **Actions** tab and watch the "Deploy Quartz site" run.
   When it goes green, your site is at `https://<your-username>.github.io/<repo-name>`.
   (If you pushed before step 3, click **Run workflow** to run it again.)

## Add your vault

Your Obsidian vault is the `content/` folder. Open `<repo>/content` as a vault
in Obsidian ("Open folder as vault"). Then:

1. Copy your `Templates/` folder into `content/` (your restored templates).
2. Add recipes to `content/Beer`, `Cider`, `Mead`, `Wine`.
3. The `.obsidian` folder inside `content/` is skipped by Quartz automatically.
   Plugins and window layout are kept out of git by `.gitignore`.
4. For syncing, use the **Obsidian Git** community plugin. Pull before you
   start editing, so you have anything your brother added.

## Connect Pages CMS

1. Sign in to Pages CMS with GitHub and install its GitHub App on this repo only.
2. Open the project, choose the `main` branch, and open **Configuration**.
   You should see the four collections.
3. **Collaborators > invite your brother by email.** According to the Pages CMS
   docs, collaborators don't need a GitHub account and can edit content but not
   the configuration.
4. First, invite a second email of your own and make a test edit, to see what
   he will see.

## Things to check on the first test

I couldn't run any of this from here, so these are the likeliest surprises:

1. **Date format.** Save one recipe with a brew date and open the file.
   Obsidian wants `YYYY-MM-DD`.
2. **Hidden `type` field.** Each entry should contain `type: beer` (cider,
   mead, wine) even though the form hides it. If not, remove `hidden: true`.
3. **Recipe body.** The visual editor may rewrite Obsidian-only syntax such as
   `> [!infobox]` callouts. Plain headings, lists and tables should be fine.
   If tables don't survive, change `body` to `type: code` with
   `options: { format: markdown }`.
4. **Style, substyle, grape are lists**, matching your Obsidian property types.
   Remove `list: true` for a single value.
5. **Ignore list.** Check that `Templates` does not appear on the site. If it
   does, the ignore pattern needs adjusting.
6. **Pages CMS plans.** Check what the free tier includes before relying on it.
