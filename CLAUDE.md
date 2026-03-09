# WordPress Automation Skill

## Quick Reference

General-purpose WordPress CLI tool: create posts, update posts, manage redirects, edit internal links, scrape pages.

### Commands

```bash
# Create post from Google Doc
python wp.py post --domain example.com --doc-url <google-doc-url>

# Recreate old page on new site
python wp.py post --domain example.com --scrape-url <old-page-url>

# Update existing post
python wp.py update --domain example.com --url <live-url> --doc-url <doc-url>

# Find and replace links across all posts
python wp.py edit-links --domain example.com --find "old.com" --replace "new.com"
python wp.py edit-links --domain example.com --csv link-fixes.csv
python wp.py edit-links --domain example.com --post-url <url> --find "/old" --replace "/new"

# Create redirects
python wp.py redirect --domain example.com --from /old --to /new
python wp.py redirect --domain example.com --csv redirects.csv
python wp.py redirect --domain example.com --detect

# Scrape a page (no WP credentials needed)
python wp.py scrape --url <page-url> --format json|html|markdown
```

### Credentials

- Passed via CLI: `--domain`, `--username`, `--password`
- If omitted, the tool prompts interactively
- Auth: HTTP Basic with WordPress Application Passwords

### Key Files

- `wp.py` - CLI entry point with subcommands
- `wp_client.py` - WordPress REST API client
- `scraper.py` - Page content extraction (readability-lxml)
- `redirects.py` - Redirect plugin detection and management
- `links.py` - Internal link find/replace
- `rankmath.py` - Rank Math SEO meta
- `gdocs.py` - Google Docs parsing (needs service account)
- `markdown_html.py` - Markdown/HTML conversion

### Redirect Plugin Support

Auto-detects installed plugin via `/wp-json/` namespaces:
- Redirection plugin (`redirection/v1`)
- Safe Redirect Manager (CPT-based)
- Rank Math Redirections (`rankmath/v1`)

### Content Sources

1. **Google Docs** (`--doc-url`) - extracts metadata + content, multi-tab support
2. **Scraped URL** (`--scrape-url`) - extracts main content from any web page
3. **JSON file** (`--content`) - pre-parsed content dict

### Rank Math SEO

- `POST /wp-json/rankmath/v1/updateMeta` with meta wrapped in `"meta"` object
- Requires "Headless CMS Support" enabled in Rank Math > General Settings

### Dry Run

All commands support `--dry-run` to preview changes without saving.

### Post Creation Checklist

When creating posts, ALWAYS:
1. Set relevant **categories** (never leave as Uncategorized) — check existing categories first
2. Add relevant **tags** — reuse existing tags where possible
3. Set a **featured image** — scrape from old page, or grab from Pexels if none exists
4. Set **Rank Math SEO meta** (title + description) unless `--skip-seo`

### Redirect Gotchas

- **WordPress multisite (subfolder installs):** Redirect paths are relative to subsite root. Use `/testimonials/` NOT `/subsite/testimonials/`
- **Rank Math Redirections:** `updateRedirection` API only supports post-level redirects (requires `objectID`). For standalone 301s, use the **Redirection plugin** instead
- **Redirection plugin install:** `POST /wp/v2/plugins` with `{slug: 'redirection', status: 'active'}`
- **Bulk delete:** `POST /redirection/v1/bulk/redirect/delete` with `{items: [id_list]}`

### Slow Servers

Always use retry logic for API calls: 3 attempts, 5s delay between retries, 45s timeout. The `wp_client.py` SSL fallback handles certificate issues.

### Free Stock Images

Pexels images are downloadable without API key:
`https://images.pexels.com/photos/{id}/pexels-photo-{id}.jpeg?auto=compress&cs=tinysrgb&w=1260&h=750`

### Google Sheets Integration

Scripts can use `gspread` with OAuth token for task tracking. Use `get_all_values()` (not `get_all_records()`) when sheets have duplicate header names.

### When Editing

- `wp_client.py` centralizes all WordPress REST API calls
- `redirects.py` auto-detects plugin — add new plugins by adding detection + create functions
- `scraper.py` uses readability-lxml — adjust `clean_html()` for edge cases
- `links.py` scans all posts/pages for URL string matches in content

### Site Theme Analysis Workflow

When analyzing a site's theme/architecture:
1. Check REST API namespaces (`/wp-json/`) to detect page builder (elementor, divi, wpbakery, beaver-builder)
2. Get active theme: `/wp/v2/themes?status=active`
3. List plugins: `/wp/v2/plugins`
4. Check custom post types: `/wp/v2/types`
5. Get homepage ID: `/wp/v2/settings` → `page_on_front`
6. Fetch homepage raw content: `/wp/v2/pages/{ID}?context=edit`
7. Scrape frontend HTML to examine section structure (classes, IDs, shortcodes vs hardcoded)
