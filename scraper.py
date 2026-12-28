import json
import re
from datetime import datetime, timezone
from urllib.parse import urljoin
from playwright.sync_api import sync_playwright

BASE_URL = "https://7daysperformance.co.uk"
TARGET_URL = f"{BASE_URL}/all-competitions"
OUTPUT_FILE = "data.json"


def parse_price(text):
    matches = re.findall(r"£\s*(\d+(?:\.\d{1,2})?)", text)
    prices = [float(m) for m in matches if float(m) < 100]
    return prices[-1] if prices else 0.0


def parse_cash_alt(text):
    m = re.search(r"Cash Alternative[:\s]*£\s*([\d,]+)", text, re.IGNORECASE)
    if m:
        return int(m.group(1).replace(",", ""))
    m = re.search(r"£\s*([\d,]{4,})", text)
    if m:
        return int(m.group(1).replace(",", ""))
    return 0


def fetch_competitions():
    competitions = []
    seen_urls = set()

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
        )
        page = context.new_page()
        page.goto(TARGET_URL, wait_until="networkidle", timeout=60000)
        page.wait_for_timeout(4000)  # Allow JS cards to finish rendering

        print("Page title:", page.title())

        # Grab all rendered links to /product/ pages via JS
        items = page.evaluate("""() => {
            const links = Array.from(document.querySelectorAll('a[href*="/product/"]'));
            return links.map(a => {
                let container = a;
                for (let i = 0; i < 4; i++) {
                    if (container.parentElement && container.innerText.length < 40) {
                        container = container.parentElement;
                    }
                }
                const heading = container.querySelector('h1, h2, h3, h4, p');
                return {
                    href: a.getAttribute('href'),
                    title: heading ? heading.innerText.trim() : a.innerText.trim(),
                    text: container.innerText.trim()
                };
            });
        }""")

        browser.close()

    for item in items:
        href = (item.get("href") or "").strip()
        if not href:
            continue
        full_url = urljoin(BASE_URL, href).split("?")[0]
        if full_url in seen_urls:
            continue

        card_text = item.get("text") or ""
        if "£" not in card_text:
            continue

        seen_urls.add(full_url)

        title = item.get("title") or full_url.rstrip("/").split("/")[-1].replace("-", " ").title()
        ticket_price = parse_price(card_text)
        cash_alt = parse_cash_alt(card_text)

        sold, total = 0, 0
        ratio_match = re.search(r"([\d,]+)\s*/\s*([\d,]+)", card_text)
        if ratio_match:
            sold = int(ratio_match.group(1).replace(",", ""))
            total = int(ratio_match.group(2).replace(",", ""))
        else:
            pct_match = re.search(r"(\d+(?:\.\d+)?)\s*%", card_text)
            if pct_match:
                pct = float(pct_match.group(1))
                total = 1000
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
