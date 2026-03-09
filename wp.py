"""
WordPress Automation CLI

General-purpose WordPress tool: create posts, update posts, manage redirects,
edit internal links, and scrape pages.

Usage:
    python wp.py post --domain example.com --doc-url <url>
    python wp.py update --domain example.com --url <live-url> --doc-url <url>
    python wp.py edit-links --domain example.com --find "old" --replace "new"
    python wp.py redirect --domain example.com --from /old --to /new
    python wp.py scrape --url <page-url>
"""

import sys
import io
import argparse
import getpass
import json

# Windows UTF-8 fix
if sys.platform == "win32":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")


def get_credentials(args):
    """Get WordPress credentials from CLI args or prompt interactively."""
    domain = getattr(args, "domain", None)
    username = getattr(args, "username", None)
    password = getattr(args, "password", None)

    if not domain:
        domain = input("WordPress domain (e.g. example.com): ").strip()
    if not username:
        username = input(f"Username for {domain}: ").strip()
    if not password:
        password = getpass.getpass(f"App password for {username}@{domain}: ")

    return domain, (username, password)


# ---------------------------------------------------------------------------
# Subcommand: post
# ---------------------------------------------------------------------------

def cmd_post(args):
    """Create a new WordPress post."""
    import wp_client
    import rankmath
    from markdown_html import markdown_to_html

    domain, auth = get_credentials(args)

    print(f"\nConnecting to {domain}...")
    if not wp_client.test_connection(domain, auth):
        print("Connection failed. Check credentials.")
        return

    # Get content from source
    content_data = _get_content(args)
    if not content_data:
        return

    title = content_data["title"]
    slug = content_data.get("slug", "")
    category = content_data.get("category", "")
    tags = content_data.get("tags", "")
    meta_title = content_data.get("meta_title", "")
    meta_description = content_data.get("meta_description", "")
    featured_image_url = content_data.get("featured_image", "") or content_data.get("og_image", "")

    # CLI overrides
    if args.category:
        category = args.category
    if args.tags:
        tags = args.tags
    if args.slug:
        slug = args.slug

    # Convert content to HTML
    if "content_html" in content_data:
        html_content = content_data["content_html"]
    else:
        html_content = markdown_to_html(content_data.get("content", ""))

    if args.dry_run:
        print(f"\n--- DRY RUN ---")
        print(f"Title: {title}")
        print(f"Slug: {slug}")
        print(f"Category: {category}")
        print(f"Tags: {tags}")
        print(f"Meta Title: {meta_title}")
        print(f"Meta Description: {meta_description[:100]}...")
        print(f"Featured Image: {featured_image_url}")
        print(f"Content length: {len(html_content)} chars")
        print(f"Status: {'draft' if args.draft else 'publish'}")
        return

    # Process categories
    category_ids = []
    if category:
        for cat_name in category.split(","):
            cat_id = wp_client.find_or_create_category(domain, auth, cat_name.strip())
            if cat_id:
                category_ids.append(cat_id)

    # Process tags
    tag_ids = []
    if tags:
        for tag_name in tags.split(","):
            tag_id = wp_client.find_or_create_tag(domain, auth, tag_name.strip())
            if tag_id:
                tag_ids.append(tag_id)

    # Upload featured image
    featured_media = None
    if featured_image_url and not args.skip_image:
        print(f"\nUploading featured image...")
        img_data, filename = wp_client.download_image(featured_image_url)
        if img_data:
            featured_media = wp_client.upload_media(domain, auth, img_data, filename)

    # Build post data
    post_data = {
        "title": title,
        "content": html_content,
        "status": "draft" if args.draft else "publish",
    }
    if slug:
        post_data["slug"] = slug
    if category_ids:
        post_data["categories"] = category_ids
    if tag_ids:
        post_data["tags"] = tag_ids
    if featured_media:
        post_data["featured_media"] = featured_media
    if args.date:
        post_data["date"] = args.date
        post_data["status"] = "future"

    print(f"\nCreating post: {title}")
    result = wp_client.create_post(domain, auth, post_data)
    if not result:
        print("Post creation failed.")
        return

    post_id = result["id"]
    post_url = result.get("link", "")
    print(f"  Post created: ID {post_id}")
    print(f"  URL: {post_url}")
    print(f"  Edit: https://{domain}/wp-admin/post.php?post={post_id}&action=edit")

    # Rank Math SEO
    if not args.skip_seo and (meta_title or meta_description):
        print(f"\nUpdating Rank Math SEO...")
        rankmath.update_meta(domain, auth, post_id, "post",
                             title=meta_title, description=meta_description)


# ---------------------------------------------------------------------------
# Subcommand: update
# ---------------------------------------------------------------------------

def cmd_update(args):
    """Update an existing WordPress post."""
    import wp_client
    import rankmath
    from markdown_html import markdown_to_html

    domain, auth = get_credentials(args)

    print(f"\nConnecting to {domain}...")
    if not wp_client.test_connection(domain, auth):
        print("Connection failed.")
        return

    # Find existing post
    print(f"\nLooking for post: {args.url}")
    post = wp_client.find_post_by_url(domain, auth, args.url)
    if not post:
        print(f"  Post not found for URL: {args.url}")
        return

    post_id = post["id"]
    post_type = post.get("post_type", "post")
    print(f"  Found: {post.get('title', {}).get('rendered', 'Untitled')} (ID: {post_id}, type: {post_type})")

    # Get new content
    content_data = _get_content(args)
    if not content_data:
        return

    if "content_html" in content_data:
        html_content = content_data["content_html"]
    else:
        html_content = markdown_to_html(content_data.get("content", ""))

    if args.dry_run:
        print(f"\n--- DRY RUN ---")
        print(f"Would update post ID {post_id}")
        print(f"New title: {content_data.get('title', '(unchanged)')}")
        print(f"Content length: {len(html_content)} chars")
        return

    update_data = {
        "content": html_content,
        "status": "publish",
    }
    if content_data.get("title"):
        update_data["title"] = content_data["title"]

    print(f"\nUpdating post {post_id}...")
    result = wp_client.update_post(domain, auth, post_id, post_type, update_data)
    if result:
        print(f"  Updated successfully")
        print(f"  URL: {result.get('link', '')}")
    else:
        print("  Update failed.")
        return

    # Rank Math SEO
    meta_title = content_data.get("meta_title", "")
    meta_description = content_data.get("meta_description", "")
    if not args.skip_seo and (meta_title or meta_description):
        print(f"\nUpdating Rank Math SEO...")
        rankmath.update_meta(domain, auth, post_id, post_type,
                             title=meta_title, description=meta_description)


# ---------------------------------------------------------------------------
# Subcommand: edit-links
# ---------------------------------------------------------------------------

def cmd_edit_links(args):
    """Find and replace internal links across posts."""
    import links

    domain, auth = get_credentials(args)

    import wp_client
    print(f"\nConnecting to {domain}...")
    if not wp_client.test_connection(domain, auth):
        print("Connection failed.")
        return

    if args.csv:
        links.bulk_replace_from_csv(domain, auth, args.csv, dry_run=args.dry_run)
    elif args.find and args.replace:
        links.bulk_replace_links(
            domain, auth, args.find, args.replace,
            post_url=getattr(args, "post_url", None),
            dry_run=args.dry_run
        )
    else:
        print("Provide --find and --replace, or --csv")


# ---------------------------------------------------------------------------
# Subcommand: redirect
# ---------------------------------------------------------------------------

def cmd_redirect(args):
    """Create 301 redirects."""
    import redirects

    domain, auth = get_credentials(args)

    import wp_client
    print(f"\nConnecting to {domain}...")
    if not wp_client.test_connection(domain, auth):
        print("Connection failed.")
        return

    # Detect only
    if args.detect:
        plugin = redirects.detect_redirect_plugin(domain, auth)
        if plugin:
            print(f"\n  Redirect plugin: {plugin}")
        return

    # Single redirect
    if getattr(args, "from_path", None) and args.to:
        if args.dry_run:
            print(f"\n  DRY RUN: {args.code} {args.from_path} -> {args.to}")
            return
        result = redirects.create_redirect(
            domain, auth, args.from_path, args.to, code=args.code
        )
        if result["success"]:
            print(f"\n  Created {args.code} redirect: {args.from_path} -> {args.to}")
            print(f"  Plugin: {result['plugin']}")
        else:
            print(f"\n  Failed: {result.get('error')}")
        return

    # Bulk from CSV
    if args.csv:
        redirect_list = redirects.load_redirects_csv(args.csv)
        print(f"\n  Loaded {len(redirect_list)} redirects from {args.csv}")
        redirects.create_redirects_bulk(
            domain, auth, redirect_list, code=args.code, dry_run=args.dry_run
        )
        return

    print("Provide --from and --to, or --csv, or --detect")


# ---------------------------------------------------------------------------
# Subcommand: scrape
# ---------------------------------------------------------------------------

def cmd_scrape(args):
    """Scrape a page and output content."""
    import scraper

    result = scraper.scrape_page(args.url)

    fmt = getattr(args, "format", "json")

    if fmt == "html":
        print(result["content_html"])
    elif fmt == "markdown":
        print(result["content_markdown"])
    else:
        # JSON output
        output = json.dumps(result, indent=2, ensure_ascii=False)
        if args.output:
            with open(args.output, "w", encoding="utf-8") as f:
                f.write(output)
            print(f"Saved to {args.output}")
        else:
            print(output)


# ---------------------------------------------------------------------------
# Content Source Helper
# ---------------------------------------------------------------------------

def _get_content(args):
    """
    Get content from the specified source (--doc-url, --scrape-url, or --content).
    Returns a dict with title, content/content_html, and metadata.
    """
    if getattr(args, "doc_url", None):
        import gdocs
        return gdocs.fetch_document(args.doc_url)

    if getattr(args, "scrape_url", None):
        import scraper
        return scraper.scrape_page(args.scrape_url)

    if getattr(args, "content", None):
        with open(args.content, "r", encoding="utf-8") as f:
            return json.load(f)

    print("Provide a content source: --doc-url, --scrape-url, or --content")
    return None


# ---------------------------------------------------------------------------
# CLI Setup
# ---------------------------------------------------------------------------

def build_parser():
    """Build argument parser with subcommands."""
    parser = argparse.ArgumentParser(
        description="WordPress Automation CLI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    # Shared credential args
    parser.add_argument("--domain", help="WordPress domain (prompted if omitted)")
    parser.add_argument("--username", help="WordPress username (prompted if omitted)")
    parser.add_argument("--password", help="App password (prompted if omitted)")

    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # --- post ---
    post_parser = subparsers.add_parser("post", help="Create a new post")
    post_parser.add_argument("--doc-url", help="Google Docs URL")
    post_parser.add_argument("--scrape-url", help="URL to scrape and recreate")
    post_parser.add_argument("--content", help="JSON file with content")
    post_parser.add_argument("--draft", action="store_true", help="Save as draft")
    post_parser.add_argument("--date", help="Schedule date (YYYY-MM-DDTHH:MM:SS)")
    post_parser.add_argument("--category", help="Category name")
    post_parser.add_argument("--tags", help="Comma-separated tags")
    post_parser.add_argument("--slug", help="URL slug")
    post_parser.add_argument("--skip-seo", action="store_true", help="Skip Rank Math meta")
    post_parser.add_argument("--skip-image", action="store_true", help="Skip featured image")
    post_parser.add_argument("--dry-run", action="store_true", help="Preview only")

    # --- update ---
    update_parser = subparsers.add_parser("update", help="Update an existing post")
    update_parser.add_argument("--url", required=True, help="Live URL of post to update")
    update_parser.add_argument("--doc-url", help="Google Docs URL with new content")
    update_parser.add_argument("--scrape-url", help="URL to scrape for replacement content")
    update_parser.add_argument("--content", help="JSON file with new content")
    update_parser.add_argument("--skip-seo", action="store_true", help="Skip Rank Math meta")
    update_parser.add_argument("--dry-run", action="store_true", help="Preview only")

    # --- edit-links ---
    links_parser = subparsers.add_parser("edit-links", help="Find and replace internal links")
    links_parser.add_argument("--find", help="URL string to find")
    links_parser.add_argument("--replace", help="URL string to replace with")
    links_parser.add_argument("--csv", help="CSV file with find,replace columns")
    links_parser.add_argument("--post-url", help="Limit to a single post URL")
    links_parser.add_argument("--dry-run", action="store_true", help="Preview only")

    # --- redirect ---
    redirect_parser = subparsers.add_parser("redirect", help="Create 301 redirects")
    redirect_parser.add_argument("--from", dest="from_path", help="Source path")
    redirect_parser.add_argument("--to", help="Destination path/URL")
    redirect_parser.add_argument("--csv", help="CSV file with from,to columns")
    redirect_parser.add_argument("--code", type=int, default=301, help="HTTP code (default: 301)")
    redirect_parser.add_argument("--detect", action="store_true", help="Detect redirect plugin only")
    redirect_parser.add_argument("--dry-run", action="store_true", help="Preview only")

    # --- scrape ---
    scrape_parser = subparsers.add_parser("scrape", help="Scrape a page")
    scrape_parser.add_argument("--url", required=True, help="URL to scrape")
    scrape_parser.add_argument("--format", choices=["json", "html", "markdown"],
                               default="json", help="Output format")
    scrape_parser.add_argument("--output", help="Save to file")

    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        return

    commands = {
        "post": cmd_post,
        "update": cmd_update,
        "edit-links": cmd_edit_links,
        "redirect": cmd_redirect,
        "scrape": cmd_scrape,
    }

    handler = commands.get(args.command)
    if handler:
        handler(args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
