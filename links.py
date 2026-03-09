"""Internal link find and replace across WordPress posts and pages."""

import csv
import re
import time
from wp_client import get_all_posts, update_post, _request


def scan_posts_for_links(domain, auth, find_text):
    """
    Fetch all posts and pages, find those containing the target URL string.

    Returns list of dicts: {id, title, slug, link, post_type, matches: [str]}
    """
    matches = []

    for post_type in ("posts", "pages"):
        print(f"  Scanning {post_type}...")
        posts = get_all_posts(domain, auth, post_type=post_type)
        type_label = "post" if post_type == "posts" else "page"

        for p in posts:
            content = p.get("content", {}).get("rendered", "")
            if find_text in content:
                # Extract all matching href values
                found_links = re.findall(
                    r'href="([^"]*' + re.escape(find_text) + r'[^"]*)"',
                    content
                )
                matches.append({
                    "id": p["id"],
                    "title": p.get("title", {}).get("rendered", "Untitled"),
                    "slug": p.get("slug", ""),
                    "link": p.get("link", ""),
                    "post_type": type_label,
                    "matches": found_links,
                    "match_count": len(found_links),
                })

    return matches


def replace_links_in_post(domain, auth, post_id, post_type, find_text, replace_text):
    """
    Find and replace URL strings in a single post's content.
    Returns {success, changes_made} or {success: False, error}.
    """
    # Fetch current content
    endpoint = "posts" if post_type == "post" else "pages"
    resp = _request("get", domain, f"/wp/v2/{endpoint}/{post_id}", auth)
    if resp.status_code != 200:
        return {"success": False, "error": f"Failed to fetch: {resp.status_code}"}

    post = resp.json()
    original_content = post.get("content", {}).get("raw", "")

    # If raw content not available, try rendered
    if not original_content:
        original_content = post.get("content", {}).get("rendered", "")

    if find_text not in original_content:
        return {"success": True, "changes_made": 0}

    new_content = original_content.replace(find_text, replace_text)
    changes = original_content.count(find_text)

    result = update_post(domain, auth, post_id, post_type, {"content": new_content})
    if result:
        return {"success": True, "changes_made": changes}
    return {"success": False, "error": "Update failed"}


def bulk_replace_links(domain, auth, find_text, replace_text,
                       post_url=None, dry_run=False):
    """
    Find and replace links across all posts/pages (or a single post).

    Args:
        find_text: URL string to find
        replace_text: URL string to replace with
        post_url: if set, only update this specific post
        dry_run: if True, show what would change without saving

    Returns summary dict.
    """
    print(f"\nLink edit: '{find_text}' -> '{replace_text}'")

    if post_url:
        # Single post mode
        from wp_client import find_post_by_url
        post = find_post_by_url(domain, auth, post_url)
        if not post:
            print(f"  Post not found: {post_url}")
            return {"total_posts": 0, "posts_updated": 0, "total_changes": 0}

        content = post.get("content", {}).get("rendered", "")
        if find_text not in content:
            print(f"  No matches found in: {post_url}")
            return {"total_posts": 1, "posts_updated": 0, "total_changes": 0}

        count = content.count(find_text)
        title = post.get("title", {}).get("rendered", "Untitled")

        if dry_run:
            print(f"\n  Would update: {title}")
            print(f"    URL: {post.get('link', '')}")
            print(f"    Changes: {count}")
            _show_replacements(content, find_text, replace_text)
            return {"total_posts": 1, "posts_updated": 1, "total_changes": count}

        result = replace_links_in_post(
            domain, auth, post["id"], post.get("post_type", "post"),
            find_text, replace_text
        )
        if result["success"]:
            print(f"  Updated: {title} ({result['changes_made']} changes)")
        return {"total_posts": 1, "posts_updated": 1 if result["success"] else 0,
                "total_changes": result.get("changes_made", 0)}

    # Full site scan mode
    affected = scan_posts_for_links(domain, auth, find_text)

    if not affected:
        print(f"  No posts contain '{find_text}'")
        return {"total_posts": 0, "posts_updated": 0, "total_changes": 0}

    print(f"\n  Found {len(affected)} posts/pages with matches:\n")

    total_changes = 0
    updated = 0

    for i, post in enumerate(affected):
        title = post["title"]
        print(f"  [{i+1}/{len(affected)}] {title}")
        print(f"    URL: {post['link']}")
        print(f"    Matches: {post['match_count']}")
        for link in post["matches"][:5]:
            print(f"      {link}")
            print(f"      -> {link.replace(find_text, replace_text)}")
        if len(post["matches"]) > 5:
            print(f"      ... and {len(post['matches']) - 5} more")

        if not dry_run:
            result = replace_links_in_post(
                domain, auth, post["id"], post["post_type"],
                find_text, replace_text
            )
            if result["success"]:
                changes = result.get("changes_made", 0)
                total_changes += changes
                updated += 1
                print(f"    -> Updated ({changes} changes)")
            else:
                print(f"    -> FAILED: {result.get('error')}")
            if i < len(affected) - 1:
                time.sleep(0.5)
        else:
            total_changes += post["match_count"]
            updated += 1

    summary = {
        "total_posts": len(affected),
        "posts_updated": updated,
        "total_changes": total_changes,
    }

    if dry_run:
        print(f"\n  DRY RUN: Would update {updated} posts with {total_changes} total changes")
    else:
        print(f"\n  Done: Updated {updated} posts with {total_changes} total changes")

    return summary


def bulk_replace_from_csv(domain, auth, csv_path, dry_run=False):
    """
    Process multiple find/replace pairs from a CSV file.
    Expected columns: find, replace
    """
    pairs = []
    with open(csv_path, "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            normalized = {k.strip().lower(): v.strip() for k, v in row.items()}
            find = normalized.get("find", "")
            replace = normalized.get("replace", "")
            if find and replace:
                pairs.append({"find": find, "replace": replace})

    if not pairs:
        print("  No valid find/replace pairs in CSV")
        return

    print(f"  Processing {len(pairs)} find/replace pairs...\n")

    for i, pair in enumerate(pairs):
        print(f"\n--- Pair {i+1}/{len(pairs)} ---")
        bulk_replace_links(domain, auth, pair["find"], pair["replace"],
                           dry_run=dry_run)


def _show_replacements(content, find_text, replace_text, max_show=5):
    """Show sample before/after replacements."""
    matches = re.findall(
        r'href="([^"]*' + re.escape(find_text) + r'[^"]*)"',
        content
    )
    for link in matches[:max_show]:
        print(f"      {link}")
        print(f"      -> {link.replace(find_text, replace_text)}")
