"""Google Docs fetching and parsing with multi-tab support.

Requires a Google service account JSON key file.
"""

import os
import re
from pathlib import Path


def _get_service():
    """Build Google Docs API service using service account credentials."""
    from google.oauth2.service_account import Credentials
    from googleapiclient.discovery import build

    sa_path = Path(os.environ.get(
        "GOOGLE_SERVICE_ACCOUNT",
        Path.home() / "google-service-account.json"
    ))
    if not sa_path.exists():
        raise FileNotFoundError(
            f"Service account not found at {sa_path}\n"
            "Set GOOGLE_SERVICE_ACCOUNT env var or place google-service-account.json in your home directory."
        )

    creds = Credentials.from_service_account_file(
        str(sa_path),
        scopes=["https://www.googleapis.com/auth/documents.readonly"]
    )
    return build("docs", "v1", credentials=creds)


def extract_doc_id(url):
    """Extract document ID from a Google Docs URL."""
    match = re.search(r'/document/d/([a-zA-Z0-9_-]+)', url)
    return match.group(1) if match else url  # Assume raw ID if no match


def _get_text_from_element(element):
    """Extract text with link preservation from a document element."""
    text_run = element.get("textRun", {})
    content = text_run.get("content", "")
    link = text_run.get("textStyle", {}).get("link", {})
    url = link.get("url", "")

    if url and content.strip():
        return f"[{content.strip()}]({url})"
    return content


def _parse_structural_element(element):
    """Parse a structural element (paragraph, table, etc.) into markdown text."""
    paragraph = element.get("paragraph", {})
    if not paragraph:
        return ""

    style = paragraph.get("paragraphStyle", {}).get("namedStyleType", "")
    elements = paragraph.get("elements", [])

    # Build text from all elements
    text_parts = []
    for el in elements:
        text_parts.append(_get_text_from_element(el))

    text = "".join(text_parts).strip()
    if not text:
        return ""

    # Clean vertical tabs from Google Docs
    text = text.replace("\x0b", " ").strip()

    # Apply heading styles
    if style == "HEADING_1":
        return f"# {text}"
    elif style == "HEADING_2":
        return f"## {text}"
    elif style == "HEADING_3":
        return f"### {text}"
    elif style == "HEADING_4":
        return f"#### {text}"

    # Check for list items (bullet points)
    bullet = paragraph.get("bullet")
    if bullet:
        return f"- {text}"

    return text


def _find_content_tab(tabs):
    """
    Find the best tab for content extraction.
    Priority: tab named "CONTENT" > tab with substantial content > first tab.
    """
    if not tabs:
        return None

    # First pass: find tab named "CONTENT"
    for tab in tabs:
        props = tab.get("tabProperties", {})
        title = props.get("title", "").strip().upper()
        if title == "CONTENT":
            return tab

    # Second pass: find tab with substantial content
    for tab in tabs:
        body = tab.get("documentTab", {}).get("body", {})
        elements = body.get("content", [])
        text_len = sum(
            len(el.get("paragraph", {}).get("elements", [{}])[0]
                .get("textRun", {}).get("content", ""))
            for el in elements if "paragraph" in el
        )
        if text_len > 100:
            return tab

    # Fallback to first tab
    return tabs[0]


def _extract_metadata(lines):
    """
    Extract metadata fields from parsed lines.
    Returns (metadata_dict, content_start_index).
    """
    metadata = {}
    content_start = 0
    patterns = {
        "meta_title": r'^Meta\s*Title\s*:\s*(.+)',
        "meta_description": r'^Meta\s*Description\s*:\s*(.+)',
        "slug": r'^(?:URL|Slug)\s*:\s*(.+)',
        "category": r'^Category\s*:\s*(.+)',
        "tags": r'^Tags?\s*:\s*(.+)',
        "author": r'^Author\s*:\s*(.+)',
        "featured_image": r'^Featured\s*Image\s*[-:]\s*(.+)',
    }

    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.upper() == "# CONTENT":
            content_start = i + 1
            continue

        matched = False
        for key, pattern in patterns.items():
            match = re.match(pattern, stripped, re.IGNORECASE)
            if match:
                value = match.group(1).strip()
                if value:
                    metadata[key] = value
                matched = True
                break

        # First heading after metadata = content starts
        if not matched and stripped.startswith("# ") and i > 0 and content_start == 0:
            content_start = i
            break

    return metadata, content_start


def fetch_document(doc_url):
    """
    Fetch and parse a Google Doc.

    Returns dict with:
        title, content (markdown), meta_title, meta_description,
        category, tags, slug, author, featured_image
    """
    service = _get_service()
    doc_id = extract_doc_id(doc_url)

    print(f"  Fetching Google Doc: {doc_id}")

    # Try with tabs support first
    try:
        doc = service.documents().get(
            documentId=doc_id,
            includeTabsContent=True
        ).execute()
    except Exception:
        doc = service.documents().get(documentId=doc_id).execute()

    doc_title = doc.get("title", "Untitled")

    # Get content from appropriate tab
    tabs = doc.get("tabs", [])
    if tabs:
        tab = _find_content_tab(tabs)
        body = tab.get("documentTab", {}).get("body", {})
    else:
        # Legacy format (no tabs)
        body = doc.get("body", {})

    elements = body.get("content", [])

    # Parse all elements to markdown lines
    lines = []
    for element in elements:
        text = _parse_structural_element(element)
        if text:
            lines.append(text)

    # Extract metadata and find content start
    metadata, content_start = _extract_metadata(lines)

    # Content is everything after metadata
    content_lines = lines[content_start:] if content_start > 0 else lines

    # Find H1 as title (first # heading in content)
    title = doc_title
    article_lines = []
    for line in content_lines:
        if line.startswith("# ") and title == doc_title:
            title = line[2:].strip()
            continue
        article_lines.append(line)

    content = "\n".join(article_lines)

    result = {
        "title": title,
        "content": content,
        "meta_title": metadata.get("meta_title", ""),
        "meta_description": metadata.get("meta_description", ""),
        "slug": metadata.get("slug", "").strip("/"),
        "category": metadata.get("category", ""),
        "tags": metadata.get("tags", ""),
        "author": metadata.get("author", ""),
        "featured_image": metadata.get("featured_image", ""),
    }

    print(f"  Title: {result['title']}")
    print(f"  Content length: {len(content)} chars")

    return result
