"""Page scraping and content extraction for recreating posts on WordPress."""

import re
import requests
from bs4 import BeautifulSoup

try:
    from readability import Document as ReadabilityDocument
    HAS_READABILITY = True
except ImportError:
    HAS_READABILITY = False

try:
    from markdownify import markdownify as md
    HAS_MARKDOWNIFY = True
except ImportError:
    HAS_MARKDOWNIFY = False


USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)


def fetch_page(url):
    """Fetch raw HTML from a URL."""
    try:
        resp = requests.get(url, headers={"User-Agent": USER_AGENT},
                            timeout=30, allow_redirects=True)
        resp.raise_for_status()
        return resp.text
    except requests.exceptions.SSLError:
        resp = requests.get(url, headers={"User-Agent": USER_AGENT},
                            timeout=30, allow_redirects=True, verify=False)
        resp.raise_for_status()
        return resp.text


def extract_meta(html):
    """Extract title, meta description, and og:image from page head."""
    soup = BeautifulSoup(html, "lxml")
    meta = {}

    # Title
    title_tag = soup.find("title")
    meta["meta_title"] = title_tag.get_text(strip=True) if title_tag else ""

    # Meta description
    desc_tag = soup.find("meta", attrs={"name": "description"})
    meta["meta_description"] = desc_tag["content"].strip() if desc_tag and desc_tag.get("content") else ""

    # OG image
    og_img = soup.find("meta", attrs={"property": "og:image"})
    meta["og_image"] = og_img["content"].strip() if og_img and og_img.get("content") else ""

    # H1 as article title
    h1 = soup.find("h1")
    meta["title"] = h1.get_text(strip=True) if h1 else meta["meta_title"]

    return meta


def extract_main_content(html):
    """
    Use readability-lxml to isolate main article content.
    Falls back to body content if readability is not installed.
    """
    if HAS_READABILITY:
        doc = ReadabilityDocument(html)
        return doc.summary()
    else:
        soup = BeautifulSoup(html, "lxml")
        # Fallback: find <article> or <main> or <div class="content">
        for selector in ["article", "main", ".entry-content", ".post-content", "#content"]:
            content = soup.select_one(selector)
            if content:
                return str(content)
        body = soup.find("body")
        return str(body) if body else html


def clean_html(html):
    """
    Post-process extracted HTML:
    - Remove inline styles, class, id, data-* attributes
    - Remove script/style/iframe/form/nav elements
    - Preserve headings, paragraphs, lists, links, images, bold, italic, tables
    """
    soup = BeautifulSoup(html, "lxml")

    # Remove unwanted elements
    for tag_name in ["script", "style", "iframe", "form", "nav", "footer",
                     "header", "aside", "noscript", "svg"]:
        for tag in soup.find_all(tag_name):
            tag.decompose()

    # Remove unwanted attributes
    allowed_attrs = {
        "a": ["href", "title", "target"],
        "img": ["src", "alt", "width", "height"],
        "td": ["colspan", "rowspan"],
        "th": ["colspan", "rowspan"],
    }
    for tag in soup.find_all(True):
        tag_name = tag.name
        keep = allowed_attrs.get(tag_name, [])
        attrs = dict(tag.attrs)
        for attr in attrs:
            if attr not in keep:
                del tag[attr]

    # Remove empty tags (except br, img, hr)
    self_closing = {"br", "img", "hr"}
    for tag in soup.find_all(True):
        if tag.name not in self_closing and not tag.get_text(strip=True) and not tag.find("img"):
            tag.decompose()

    # Get inner content (skip wrapping <html><body> from lxml)
    body = soup.find("body")
    if body:
        return "".join(str(child) for child in body.children).strip()
    return str(soup).strip()


def extract_images(html, base_url=""):
    """Extract all images with src and alt from HTML content."""
    soup = BeautifulSoup(html, "lxml")
    images = []
    for img in soup.find_all("img"):
        src = img.get("src", "")
        if src and not src.startswith("data:"):
            # Resolve relative URLs
            if src.startswith("//"):
                src = "https:" + src
            elif src.startswith("/") and base_url:
                from urllib.parse import urlparse
                parsed = urlparse(base_url)
                src = f"{parsed.scheme}://{parsed.netloc}{src}"
            images.append({"src": src, "alt": img.get("alt", "")})
    return images


def html_to_markdown(html):
    """Convert HTML to markdown using markdownify."""
    if HAS_MARKDOWNIFY:
        return md(html, heading_style="ATX", strip=["div", "span"])
    # Basic fallback
    soup = BeautifulSoup(html, "lxml")
    return soup.get_text("\n", strip=True)


def scrape_page(url, output_format="json"):
    """
    Fetch and extract clean content from a web page.

    Args:
        url: Page URL to scrape
        output_format: 'json', 'html', or 'markdown'

    Returns dict with:
        title, meta_title, meta_description, og_image,
        content_html, content_markdown, images, url
    """
    print(f"Scraping: {url}")
    raw_html = fetch_page(url)
    meta = extract_meta(raw_html)

    main_html = extract_main_content(raw_html)
    content_html = clean_html(main_html)
    images = extract_images(content_html, base_url=url)

    result = {
        "url": url,
        "title": meta["title"],
        "meta_title": meta["meta_title"],
        "meta_description": meta["meta_description"],
        "og_image": meta["og_image"],
        "content_html": content_html,
        "content_markdown": html_to_markdown(content_html),
        "images": images,
    }

    return result
