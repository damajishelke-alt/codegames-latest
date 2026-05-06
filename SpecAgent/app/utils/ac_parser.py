import html
import re
from bs4 import BeautifulSoup


def decode_html(raw: str | None) -> str:
    if not raw:
        return ""
    decoded = html.unescape(raw)
    decoded = decoded.replace("\xa0", " ")
    return decoded


def parse_acceptance_criteria(raw_html: str | None) -> list[dict]:
    decoded = decode_html(raw_html)
    if not decoded.strip():
        return []

    soup = BeautifulSoup(decoded, "html.parser")

    # 1) <li> tags
    li_items = [li.get_text(" ", strip=True) for li in soup.find_all("li") if li.get_text(" ", strip=True)]
    if li_items:
        return [{"number": i + 1, "text": item} for i, item in enumerate(li_items)]

    text = soup.get_text("\n")
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]

    # 2) bullets
    bullet_re = re.compile(r"^[•●\-*]\s+(.*)$")
    bullet_items = []
    for line in lines:
        match = bullet_re.match(line)
        if match:
            bullet_items.append(match.group(1).strip())
    if bullet_items:
        return [{"number": i + 1, "text": item} for i, item in enumerate(bullet_items)]

    # 3) numbered items
    numbered_re = re.compile(r"^\d+[\.)]\s+(.*)$")
    numbered_items = []
    for line in lines:
        match = numbered_re.match(line)
        if match:
            numbered_items.append(match.group(1).strip())
    if numbered_items:
        return [{"number": i + 1, "text": item} for i, item in enumerate(numbered_items)]

    # 4) fallback line-by-line
    return [{"number": i + 1, "text": line} for i, line in enumerate(lines)]
