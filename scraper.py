import json
import re
from datetime import datetime, timezone
import cloudscraper
from bs4 import BeautifulSoup

URL = "https://7daysperformance.co.uk/competitions/"
OUTPUT_FILE = "data.json"


def parse_number(text):
    if not text:
        return 0.0
    cleaned = re.sub(r"[^\d.]", "", text)
    try:
        return float(cleaned)
    except ValueError:
        return 0.0


def fetch_competitions():
    scraper = cloudscraper.create_scraper(
        browser={"browser": "chrome", "platform": "windows", "mobile": False}
    )
    response = scraper.get(URL, timeout=30)
    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")
    competitions = []

    # Target standard WooCommerce / competition product cards
    cards = soup.select("li.product, div.competition-card, article.product")

    for idx, card in enumerate(cards):
        title_el = card.select_one("h2, h3, .woocommerce-loop-product__title")
        link_el = card.select_one("a[href]")
        price_el = card.select_one(".price, .woocommerce-Price-amount")

        if not title_el or not link_el:
            continue

        title = title_el.get_text(strip=True)
        link = link_el["href"]
        ticket_price = parse_number(price_el.get_text(strip=True)) if price_el else 0.0

        # Extract ticket counts (e.g., "1,250 / 5,000" or "75% Sold")
        card_text = card.get_text(" ", strip=True)
        sold, total = 0, 0

        ratio_match = re.search(r"([\d,]+)\s*/\s*([\d,]+)", card_text)
        if ratio_match:
            sold = int(ratio_match.group(1).replace(",", ""))
            total = int(ratio_match.group(2).replace(",", ""))
        else:
            # Fallback if only percentage sold is shown on the listing card
            pct_match = re.search(r"(\d+(?:\.\d+)?)\s*%", card_text)
            if pct_match:
                pct = float(pct_match.group(1))
                total = 1000  # Placeholder until individual page is parsed
                sold = int((pct / 100.0) * total)

        # Estimate cash alternative if mentioned in title (e.g., "£50,000 Cash")
        cash_match = re.search(r"£\s*([\d,]+)", title)
        cash_alt = int(cash_match.group(1).replace(",", "")) if cash_match else 0

        competitions.append({
            "id": f"7dp-{idx + 1}",
            "site": "7 Days Performance",
            "title": title,
            "url": link,
            "ticketPrice": ticket_price,
            "ticketsSold": sold,
            "maxTickets": total,
            "cashAlternative": cash_alt,
            "closingTime": None,  # Populated if countdown timestamp is present
            "lastUpdated": datetime.now(timezone.utc).isoformat()
        })

    return competitions


if __name__ == "__main__":
    try:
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
    except Exception as e:
        print(f"Scrape failed: {e}")
        raise SystemExit(1)
