"""Rank Math SEO meta operations via REST API."""

from wp_client import _request


def check_available(domain, auth):
    """Check if Rank Math REST API is available."""
    try:
        resp = _request("get", domain, "/rankmath/v1", auth)
        return resp.status_code == 200
    except Exception:
        return False


def update_meta(domain, auth, post_id, object_type="post",
                title=None, description=None, focus_keyword=None):
    """
    Update Rank Math SEO meta for a post or page.

    Requires "Headless CMS Support" enabled in Rank Math > General Settings.
    Returns True on success, False on failure.
    """
    meta = {}
    if title:
        meta["rank_math_title"] = title
    if description:
        meta["rank_math_description"] = description
    if focus_keyword:
        meta["rank_math_focus_keyword"] = focus_keyword

    if not meta:
        return True  # Nothing to update

    payload = {
        "objectID": post_id,
        "objectType": object_type,
        "meta": meta,
    }

    try:
        resp = _request("post", domain, "/rankmath/v1/updateMeta", auth,
                        json=payload)
        if resp.status_code == 200:
            print(f"  Rank Math meta updated for {object_type} {post_id}")
            return True
        elif resp.status_code == 404:
            print(f"  Rank Math API not found. Enable 'Headless CMS Support' in Rank Math settings.")
        else:
            print(f"  Rank Math update failed: {resp.status_code} {resp.text[:200]}")
    except Exception as e:
        print(f"  Rank Math error: {e}")
    return False
