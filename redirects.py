"""Redirect plugin detection and 301 redirect management."""

import csv
import time
from wp_client import _request, get_rest_namespaces


# ---------------------------------------------------------------------------
# Plugin Detection
# ---------------------------------------------------------------------------

def detect_redirect_plugin(domain, auth):
    """
    Detect which redirect plugin is installed by checking REST API namespaces.

    Returns: 'redirection' | 'rankmath' | 'safe-redirect-manager' | None
    """
    namespaces = get_rest_namespaces(domain, auth)

    # Redirection plugin (most reliable API)
    if "redirection/v1" in namespaces:
        print(f"  Detected: Redirection plugin")
        return "redirection"

    # Rank Math (check if redirections module is available)
    if "rankmath/v1" in namespaces:
        # Probe the redirections endpoint
        try:
            resp = _request("get", domain, "/rankmath/v1/redirections", auth)
            if resp.status_code != 404:
                print(f"  Detected: Rank Math Redirections")
                return "rankmath"
        except Exception:
            pass

    # Safe Redirect Manager (CPT-based, check if REST is exposed)
    try:
        resp = _request("get", domain, "/wp/v2/redirect_rule", auth,
                        params={"per_page": 1})
        if resp.status_code == 200:
            print(f"  Detected: Safe Redirect Manager")
            return "safe-redirect-manager"
    except Exception:
        pass

    print(f"  No redirect plugin detected on {domain}")
    print(f"  Install one of: Redirection, Safe Redirect Manager, or enable Rank Math Redirections")
    return None


# ---------------------------------------------------------------------------
# Plugin-Specific Redirect Creation
# ---------------------------------------------------------------------------

def _create_redirection_plugin(domain, auth, from_path, to_path, code=301):
    """Create redirect via Redirection plugin API."""
    payload = {
        "url": from_path,
        "match_data": {
            "source": {
                "flag_regex": False,
                "flag_trailing": True,
                "flag_case": True,
                "flag_query": "exact",
            }
        },
        "match_type": "url",
        "action_type": "url",
        "action_code": code,
        "action_data": {"url": to_path},
        "group_id": 1,  # Default group
    }
    resp = _request("post", domain, "/redirection/v1/redirect", auth, json=payload)
    if resp.status_code in (200, 201):
        return {"success": True}
    return {"success": False, "error": f"{resp.status_code}: {resp.text[:200]}"}


def _create_rankmath_redirect(domain, auth, from_path, to_path, code=301):
    """Create redirect via Rank Math API."""
    payload = {
        "url_to_redirect": from_path,
        "redirect_to": to_path,
        "header_code": code,
    }
    resp = _request("post", domain, "/rankmath/v1/redirections", auth, json=payload)
    if resp.status_code in (200, 201):
        return {"success": True}
    return {"success": False, "error": f"{resp.status_code}: {resp.text[:200]}"}


def _create_safe_redirect_manager(domain, auth, from_path, to_path, code=301):
    """Create redirect via Safe Redirect Manager (custom post type)."""
    payload = {
        "title": f"{from_path} -> {to_path}",
        "status": "publish",
        "meta": {
            "_redirect_rule_from": from_path,
            "_redirect_rule_to": to_path,
            "_redirect_rule_status_code": code,
        }
    }
    resp = _request("post", domain, "/wp/v2/redirect_rule", auth, json=payload)
    if resp.status_code in (200, 201):
        return {"success": True}
    return {"success": False, "error": f"{resp.status_code}: {resp.text[:200]}"}


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

_PLUGIN_HANDLERS = {
    "redirection": _create_redirection_plugin,
    "rankmath": _create_rankmath_redirect,
    "safe-redirect-manager": _create_safe_redirect_manager,
}


def create_redirect(domain, auth, from_path, to_path, code=301, plugin=None):
    """
    Create a single redirect using the detected (or specified) plugin.

    Returns: {success: bool, plugin: str, from: str, to: str, error: str|None}
    """
    if plugin is None:
        plugin = detect_redirect_plugin(domain, auth)

    if plugin is None:
        return {
            "success": False, "plugin": None,
            "from": from_path, "to": to_path,
            "error": "No redirect plugin detected"
        }

    handler = _PLUGIN_HANDLERS.get(plugin)
    if not handler:
        return {
            "success": False, "plugin": plugin,
            "from": from_path, "to": to_path,
            "error": f"Unsupported plugin: {plugin}"
        }

    result = handler(domain, auth, from_path, to_path, code)
    return {
        "success": result["success"],
        "plugin": plugin,
        "from": from_path,
        "to": to_path,
        "error": result.get("error"),
    }


def create_redirects_bulk(domain, auth, redirects, code=301, plugin=None, dry_run=False):
    """
    Create multiple redirects from a list of {from, to} dicts.

    Args:
        redirects: list of dicts with 'from' and 'to' keys
        code: HTTP status code (default 301)
        plugin: force a specific plugin (auto-detect if None)
        dry_run: if True, only print what would be created

    Returns: {total, created, failed, results: []}
    """
    if plugin is None:
        plugin = detect_redirect_plugin(domain, auth)
        if plugin is None and not dry_run:
            return {"total": len(redirects), "created": 0, "failed": len(redirects),
                    "results": [], "error": "No redirect plugin detected"}

    summary = {"total": len(redirects), "created": 0, "failed": 0, "results": []}

    for i, r in enumerate(redirects):
        from_path = r.get("from", "").strip()
        to_path = r.get("to", "").strip()
        redirect_code = r.get("code", code)

        if not from_path or not to_path:
            print(f"  [{i+1}/{len(redirects)}] SKIP - missing from/to")
            summary["failed"] += 1
            continue

        if dry_run:
            print(f"  [{i+1}/{len(redirects)}] {redirect_code} {from_path} -> {to_path}")
            summary["created"] += 1
            continue

        result = create_redirect(domain, auth, from_path, to_path,
                                 code=redirect_code, plugin=plugin)
        summary["results"].append(result)

        if result["success"]:
            print(f"  [{i+1}/{len(redirects)}] OK  {from_path} -> {to_path}")
            summary["created"] += 1
        else:
            print(f"  [{i+1}/{len(redirects)}] FAIL {from_path} -> {to_path}: {result['error']}")
            summary["failed"] += 1

        # Small delay to avoid rate limiting
        if i < len(redirects) - 1:
            time.sleep(0.5)

    return summary


def load_redirects_csv(csv_path):
    """
    Load redirects from a CSV file.
    Expected columns: from, to (optional: code)
    """
    redirects = []
    with open(csv_path, "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            # Normalize column names (lowercase, strip)
            normalized = {k.strip().lower(): v.strip() for k, v in row.items()}
            entry = {
                "from": normalized.get("from", ""),
                "to": normalized.get("to", ""),
            }
            if "code" in normalized:
                try:
                    entry["code"] = int(normalized["code"])
                except ValueError:
                    pass
            if entry["from"] and entry["to"]:
                redirects.append(entry)
    return redirects
