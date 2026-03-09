"""Markdown to HTML conversion utilities for WordPress content."""

import re


def strip_bold_from_header(text):
    """Remove ** markers from header text."""
    return re.sub(r'\*\*(.+?)\*\*', r'\1', text)


def convert_inline_markdown(text):
    """Convert inline markdown (links, bold, italic) to HTML."""
    # Links: [text](url)
    text = re.sub(r'\[([^\]]+)\]\(([^)]+)\)', r'<a href="\2">\1</a>', text)
    # Bold: **text**
    text = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', text)
    # Italic: *text*
    text = re.sub(r'(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)', r'<em>\1</em>', text)
    return text


def markdown_to_html(content):
    """
    Convert markdown content to WordPress-compatible HTML.

    Handles: headings (h2-h4), lists (ul/li), links, bold, italic, paragraphs.
    H1 is skipped (used as post title in WordPress).
    """
    if not content:
        return ""

    lines = content.split('\n')
    html_parts = []
    in_list = False
    paragraph_lines = []

    def flush_paragraph():
        if paragraph_lines:
            text = ' '.join(paragraph_lines)
            text = convert_inline_markdown(text)
            html_parts.append(f'<p>{text}</p>')
            paragraph_lines.clear()

    def close_list():
        nonlocal in_list
        if in_list:
            html_parts.append('</ul>')
            in_list = False

    for line in lines:
        stripped = line.strip()

        if not stripped:
            flush_paragraph()
            close_list()
            continue

        # Headings
        heading_match = re.match(r'^(#{1,4})\s+(.+)$', stripped)
        if heading_match:
            flush_paragraph()
            close_list()
            level = len(heading_match.group(1))
            text = strip_bold_from_header(heading_match.group(2))
            text = convert_inline_markdown(text)
            # Skip H1 (used as title), map ## -> h2, ### -> h3, #### -> h4
            if level == 1:
                continue
            html_parts.append(f'<h{level}>{text}</h{level}>')
            continue

        # List items: - item or * item
        list_match = re.match(r'^[-*]\s+(.+)$', stripped)
        if list_match:
            flush_paragraph()
            if not in_list:
                html_parts.append('<ul>')
                in_list = True
            item_text = convert_inline_markdown(list_match.group(1))
            html_parts.append(f'<li>{item_text}</li>')
            continue

        # Regular text -> paragraph
        close_list()
        paragraph_lines.append(stripped)

    flush_paragraph()
    close_list()

    return '\n'.join(html_parts)
