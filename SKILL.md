---
name: wordpress
description: WordPress automation - create/update posts, manage redirects, edit internal links, scrape pages
---

# WordPress Automation Skill

Use this skill when the user needs to interact with WordPress sites: creating posts, updating content, setting up 301 redirects, editing internal links, or scraping pages for content migration.

## Available Commands

### Create Post
```bash
python wp.py post --domain <domain> --doc-url <google-doc-url>
python wp.py post --domain <domain> --scrape-url <old-page-url>
```
Options: `--draft`, `--date`, `--category`, `--tags`, `--slug`, `--skip-seo`, `--skip-image`, `--dry-run`

### Update Post
```bash
python wp.py update --domain <domain> --url <live-url> --doc-url <doc-url>
python wp.py update --domain <domain> --url <live-url> --scrape-url <old-url>
```
Options: `--skip-seo`, `--dry-run`

### Edit Internal Links
```bash
python wp.py edit-links --domain <domain> --find "old-url" --replace "new-url"
python wp.py edit-links --domain <domain> --csv link-fixes.csv
python wp.py edit-links --domain <domain> --post-url <url> --find "/old" --replace "/new"
```
Options: `--dry-run`

### Redirects
```bash
python wp.py redirect --domain <domain> --from /old-path --to /new-path
python wp.py redirect --domain <domain> --csv redirects.csv
python wp.py redirect --domain <domain> --detect
```
Options: `--code 301`, `--dry-run`

### Scrape Page
```bash
python wp.py scrape --url <page-url> --format json|html|markdown
```
No WordPress credentials needed for scraping.

## Credentials

WordPress credentials (`--domain`, `--username`, `--password`) are prompted interactively if not provided via CLI flags. Uses Application Passwords for authentication.

## Google Docs

The `--doc-url` option requires a Google service account JSON key file.

## Google Sheets Integration

Scripts can use `gspread` with OAuth token to track task status. Use `get_all_values()` over `get_all_records()` when sheets have duplicate headers.
