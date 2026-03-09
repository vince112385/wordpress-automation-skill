"""WordPress REST API client for auth, CRUD operations, and media uploads."""

import re
import requests
from urllib.parse import urlparse


# ---------------------------------------------------------------------------
# Connection & Auth
# ---------------------------------------------------------------------------

def _api_url(domain, path):
    """Build full API URL for a domain."""
    return f"https://{domain}/wp-json{path}"


def _request(method, domain, path, auth, **kwargs):
    """
    Make an authenticated request to the WordPress REST API.
    Retries with verify=False on SSL errors.
    """
    url = _api_url(domain, path)
    kwargs.setdefault("timeout", 30)
    try:
        resp = getattr(requests, method)(url, auth=auth, **kwargs)
    except requests.exceptions.SSLError:
        print(f"  SSL error, retrying without verification...")
        kwargs["verify"] = False
        resp = getattr(requests, method)(url, auth=auth, **kwargs)
    return resp


def test_connection(domain, auth):
    """
    Verify WordPress connection and credentials.
    Returns user display name on success, None on failure.
    """
    try:
        resp = _request("get", domain, "/wp/v2/users/me", auth)
        if resp.status_code == 200:
            user = resp.json()
            name = user.get("name", user.get("slug", "unknown"))
            print(f"  Connected as: {name}")
            return name
        else:
            print(f"  Auth failed: {resp.status_code} {resp.text[:200]}")
            return None
    except Exception as e:
        print(f"  Connection error: {e}")
        return None


# ---------------------------------------------------------------------------
# REST API Discovery
# ---------------------------------------------------------------------------

def get_rest_namespaces(domain, auth):
    """GET /wp-json/ and return available namespace strings."""
    try:
        resp = _request("get", domain, "/", auth)
        if resp.status_code == 200:
            return resp.json().get("namespaces", [])
    except Exception:
        pass
    return []


# ---------------------------------------------------------------------------
# Categories & Tags
# ---------------------------------------------------------------------------

def _get_all_terms(domain, auth, taxonomy):
    """Paginated fetch of all terms for a taxonomy (categories or tags)."""
    terms = []
    page = 1
    while True:
        resp = _request("get", domain, f"/wp/v2/{taxonomy}",
                        auth, params={"per_page": 100, "page": page})
        if resp.status_code != 200:
            break
        batch = resp.json()
        if not batch:
            break
        terms.extend(batch)
        if len(batch) < 100:
            break
        page += 1
    return terms


def get_categories(domain, auth):
    """Fetch all categories."""
    return _get_all_terms(domain, auth, "categories")


def get_tags(domain, auth):
    """Fetch all tags."""
    return _get_all_terms(domain, auth, "tags")


def find_or_create_category(domain, auth, name):
    """Find category by name (case-insensitive) or create it. Returns ID or None."""
    categories = get_categories(domain, auth)
    name_lower = name.strip().lower()
    for cat in categories:
        if cat["name"].lower() == name_lower or cat["slug"].lower() == name_lower:
            return cat["id"]
    # Create
    resp = _request("post", domain, "/wp/v2/categories", auth,
                    json={"name": name.strip()})
    if resp.status_code == 201:
        return resp.json()["id"]
    print(f"  Failed to create category '{name}': {resp.status_code}")
    return None


def find_or_create_tag(domain, auth, name):
    """Find tag by name (case-insensitive) or create it. Returns ID or None."""
    tags = get_tags(domain, auth)
    name_lower = name.strip().lower()
    for tag in tags:
        if tag["name"].lower() == name_lower or tag["slug"].lower() == name_lower:
            return tag["id"]
    # Create
    resp = _request("post", domain, "/wp/v2/tags", auth,
                    json={"name": name.strip()})
    if resp.status_code == 201:
        return resp.json()["id"]
    print(f"  Failed to create tag '{name}': {resp.status_code}")
    return None


# ---------------------------------------------------------------------------
# Posts & Pages
# ---------------------------------------------------------------------------

def extract_slug_from_url(url):
    """Extract the last path segment (slug) from a URL."""
    path = urlparse(url).path.rstrip("/")
    return path.split("/")[-1] if path else None


def find_post_by_slug(domain, auth, slug):
    """
    Search for a post or page by slug (any status).
    Returns the post/page dict with an added 'post_type' field, or None.
    """
    for post_type in ("posts", "pages"):
        resp = _request("get", domain, f"/wp/v2/{post_type}",
                        auth, params={"slug": slug, "status": "any"})
        if resp.status_code == 200:
            results = resp.json()
            if results:
                result = results[0]
                result["post_type"] = "post" if post_type == "posts" else "page"
                return result
    return None


def find_post_by_url(domain, auth, url):
    """Extract slug from URL and find the post/page."""
    slug = extract_slug_from_url(url)
    if not slug:
        print(f"  Could not extract slug from: {url}")
        return None
    return find_post_by_slug(domain, auth, slug)


def create_post(domain, auth, post_data):
    """
    Create a new WordPress post.

    post_data keys: title, content, status, slug, categories (list of IDs),
                    tags (list of IDs), featured_media (int), date (str)
    Returns post dict on success, None on failure.
    """
    resp = _request("post", domain, "/wp/v2/posts", auth, json=post_data)
    if resp.status_code == 201:
        return resp.json()
    print(f"  Failed to create post: {resp.status_code} {resp.text[:300]}")
    return None


def update_post(domain, auth, post_id, post_type, data):
    """
    Update an existing post or page.
    post_type: 'post' or 'page'
    """
    endpoint = "/wp/v2/posts" if post_type == "post" else "/wp/v2/pages"
    resp = _request("post", domain, f"{endpoint}/{post_id}", auth, json=data)
    if resp.status_code == 200:
        return resp.json()
    print(f"  Failed to update {post_type} {post_id}: {resp.status_code} {resp.text[:300]}")
    return None


def get_all_posts(domain, auth, post_type="posts"):
    """
    Paginated fetch of all posts or pages (any status).
    Returns list of post dicts with id, title, slug, link, content.
    """
    all_posts = []
    page = 1
    endpoint = f"/wp/v2/{post_type}"
    while True:
        resp = _request("get", domain, endpoint, auth,
                        params={"per_page": 100, "page": page, "status": "any"})
        if resp.status_code != 200:
            break
        batch = resp.json()
        if not batch:
            break
        all_posts.extend(batch)
        if len(batch) < 100:
            break
        page += 1
    return all_posts


# ---------------------------------------------------------------------------
# Media
# ---------------------------------------------------------------------------

def download_image(url):
    """
    Download image from a URL. Supports Google Drive share links.
    Returns (bytes, filename) or (None, None).
    """
    # Google Drive link conversion
    drive_patterns = [
        r'drive\.google\.com/file/d/([^/]+)',
        r'drive\.google\.com/open\?id=([^&]+)',
        r'drive\.google\.com/uc\?.*id=([^&]+)',
    ]
    for pattern in drive_patterns:
        match = re.search(pattern, url)
        if match:
            file_id = match.group(1)
            url = f"https://drive.google.com/uc?export=download&id={file_id}"
            break

    try:
        resp = requests.get(url, timeout=30, allow_redirects=True)
        if resp.status_code == 200 and len(resp.content) > 100:
            # Guess filename from URL or content-disposition
            content_disp = resp.headers.get("content-disposition", "")
            if "filename=" in content_disp:
                filename = re.findall(r'filename="?([^";\n]+)', content_disp)[0]
            else:
                path = urlparse(url).path
                filename = path.split("/")[-1] or "image.jpg"
                if "." not in filename:
                    filename = "image.jpg"
            return resp.content, filename
    except Exception as e:
        print(f"  Image download failed: {e}")
    return None, None


def upload_media(domain, auth, image_data, filename):
    """
    Upload an image to the WordPress media library.
    Returns media ID on success, None on failure.
    """
    content_type_map = {
        ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
        ".png": "image/png", ".gif": "image/gif",
        ".webp": "image/webp", ".svg": "image/svg+xml",
    }
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ".jpg"
    content_type = content_type_map.get(ext, "image/jpeg")

    headers = {
        "Content-Disposition": f'attachment; filename="{filename}"',
        "Content-Type": content_type,
    }
    try:
        resp = _request("post", domain, "/wp/v2/media", auth,
                        headers=headers, data=image_data)
        if resp.status_code == 201:
            media_id = resp.json()["id"]
            print(f"  Uploaded media: {filename} (ID: {media_id})")
            return media_id
        print(f"  Media upload failed: {resp.status_code} {resp.text[:200]}")
    except Exception as e:
        print(f"  Media upload error: {e}")
    return None
