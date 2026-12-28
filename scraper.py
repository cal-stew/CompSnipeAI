import json
import re
from datetime import datetime, timezone
from urllib.parse import urljoin
import cloudscraper
from bs4 import BeautifulSoup

BASE_URL = "https://7daysperformance.co.uk"
URLS_TO_TRY = [
    f"{BASE_URL}/all-competitions",
    f"{BASE_URL}/today",
    BASE_URL,
]
OUTPUT_FILE = "data.json"


def parse_price(text):
    # Match ticket prices like £0.39, £1.50, £9.99 (ignore large cash prizes like £27,000)
    matches = re.findall(r"£\s*(\d+(?:\.\d{1,2})?)", text)
    prices = [float(m) for m in matches if float(m) < 100]
    return prices[-1] if prices else 0.0


def parse_cash_alt(text):
    # First look for explicit "Cash Alternative: £27,000"
    m = re.search(r"Cash Alternative[:\s]*£\s*([\d,]+)", text, re.IGNORECASE)
    if m:
        return int(m.group(1).replace(",", ""))
    # Fallback: look for large £ amounts in the title (e.g., "Win £10,000 Cash")
    m = re.search(r"£\s*([\d,]{4,})", text)
    if m:
        return int(m.group(1).replace(",", ""))
    return 0


def parse_cards_from_html(html):
    soup = BeautifulSoup(html, "html.parser")
    competitions = []
    seen_urls = set()

    # Find every link pointing to a /product/ page
    for link_el in soup.select('a[href*="/product/"]'):
        href = link_el.get("href", "").strip()
        if not href:
            continue
        full_url = urljoin(BASE_URL, href).split("?")[0]
        if full_url in seen_urls:
            continue

        # Walk up to the nearest container that holds price/sold info
        card = link_el
        for _ in range(4):
            if card.parent and len(card.get_text(" ", strip=True)) < 40:
                card = card.parent
            else:
                break

        card_text = card.get_text(" ", strip=True)
        if not card_text or "£" not in card_text:
            continue

        seen_urls.add(full_url)

        # Extract title from heading or link text
        title_el = card.select_one("h1, h2, h3, h4, p")
        title = title_el.get_text(" ", strip=True) if title_el else link_el.get_text(" ", strip=True)
        if not title or len(title) < 4:
            title = full_url.rstrip("/").split("/")[-1].replace("-", " ").title()

        ticket_price = parse_price(card_text)
        cash_alt = parse_cash_alt(card_text)

        # Extract ticket ratio (e.g., "17,245 / 24,999") or percentage ("sold: 68 %")
        sold, total = 0, 0
        ratio_match = re.search(r"([\d,]+)\s*/\s*([\d,]+)", card_text)
        if ratio_match:
            sold = int(ratio_match.group(1).replace(",", ""))
            total = int(ratio_match.group(2).replace(",", ""))
        else:
            pct_match = re.search(r"sold[:\s]*(\d+(?:\.\d+)?)\s*%", card_text, re.IGNORECASE)
            if not pct_match:
                pct_match = re.search(r"(\d+(?:\.\d+)?)\s*%", card_text)
            if pct_match:
                pct = float(pct_match.group(1))
                total = 1000  # Estimated base when only % is shown on the listing grid
                sold = int((pct / 100.0) * total)

        competitions.append({
            "id": f"7dp-{len(competitions) + 1}",
            "site": "7 Days Performance",
            "title": title[:120],
            "url": full_url,
            "ticketPrice": ticket_price,
            "ticketsSold": sold,
            "maxTickets": total,
            "cashAlternative": cash_alt,
            "closingTime": None,
            "lastUpdated": datetime.now(timezone.utc).isoformat(),
        })

    return competitions


def fetch_competitions():
    scraper = cloudscraper.create_scraper(
        browser={"browser": "chrome", "platform": "windows", "mobile": False}
    )

    for url in URLS_TO_TRY:
        print(f"Trying {url}...")
        resp = scraper.get(url, timeout=30)
        print(f"Status: {resp.status_code}, Length: {len(resp.text)} chars")
        if resp.status_code != 200:
            continue

        comps = parse_cards_from_html(resp.text)
        print(f"Found {len(comps)} competitions on {url}")
        if comps:
            return comps

    return []


if __name__ == "__main__":
    data = fetch_competitions()
    payload = {
        "source": "7 Days Performance",
        "updatedAt": datetime.now(timezone.utc).isoformat(),
        "count": len(data),
        "competitions": data,
    }
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
    print(f"Saved {len(data)} competitions to {OUTPUT_FILE}")
