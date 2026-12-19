import csv
import io
import re
import urllib.request
import xml.etree.ElementTree as ET

SOURCE = "https://feed-xml-reader.webstore.net.br/feed/easyonline.com.br"
COLUMNS = [
    "item_id", "title", "description", "url", "brand", "seller_name",
    "image_url", "availability", "price", "sale_price",
    "target_countries", "store_country"
]
AVAILABILITY = {
    "in stock": "in_stock",
    "out of stock": "out_of_stock",
    "in_stock": "in_stock",
    "out_of_stock": "out_of_stock",
    "preorder": "pre_order",
    "pre_order": "pre_order",
    "backorder": "backorder",
}
NS = {"g": "http://base.google.com/ns/1.0"}


def parse_cents(text):
    if not text:
        return 0
    m = re.match(r"^(\d+)(?:\.(\d{1,2}))? BRL$", text.strip())
    if not m:
        return 0
    reais = int(m.group(1))
    centavos = int((m.group(2) or "").ljust(2, "0"))
    return reais * 100 + centavos


def format_brl(cents):
    return f"{cents / 100:.2f} BRL"


def clean_text(text):
    if not text:
        return ""
    return re.sub(r"[\r\n\t]+", " ", text).strip()


def get_tag(item, tag, ns=None):
    el = item.find(tag, ns) if ns else item.find(tag)
    return el.text.strip() if el is not None and el.text else ""


def main():
    req = urllib.request.Request(
        SOURCE,
        headers={"Accept": "application/xml, text/xml, */*", "User-Agent": "EasyOnlineFeedBot/1.0"}
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        xml_data = resp.read().decode("utf-8")

    root = ET.fromstring(xml_data)
    items = root.findall(".//item")
    if not items:
        raise RuntimeError("Nenhum item encontrado no XML.")

    rows = []
    seen_ids = set()
    skipped = 0

    for item in items:
        item_id = get_tag(item, "g:id", NS)
        if not item_id or item_id in seen_ids or item_id == "WEBSTO":
            skipped += 1
            continue
        seen_ids.add(item_id)

        title = clean_text(get_tag(item, "title"))
        brand = clean_text(get_tag(item, "g:brand", NS))
        url = get_tag(item, "link")
        image = get_tag(item, "g:image_link", NS)
        status = AVAILABILITY.get(get_tag(item, "g:availability", NS).lower())
        price = parse_cents(get_tag(item, "g:price", NS))
        sale_text = get_tag(item, "g:sale_price", NS)
        sale = parse_cents(sale_text)
        description = clean_text(get_tag(item, "description"))[:5000]

        bad_formula = any(v.startswith(("=", "+", "@", "-")) for v in (item_id, title, brand, description))
        bad_url = not re.match(r"^https://(?:www\.)?easyonline\.com\.br/[^\s/?#][^\s]*$", url, re.I)
        bad_img = not re.match(r"^https://cdn-feeds\.lojaswebstore\.com\.br/files/29701/[^\s]+$", image, re.I)
        bad_sale = bool(sale_text and (not sale or sale > price))

        if bad_formula or not title or not brand or not description or not status or not price or bad_url or bad_img or bad_sale:
            skipped += 1
            continue

        rows.append([
            item_id,
            title,
            description,
            url,
            brand,
            "EasyOnline",
            image,
            status,
            format_brl(price),
            format_brl(sale) if (sale and sale < price) else "",
            "BR",
            "BR",
        ])

    if len(rows) < 1000 or skipped > len(items) * 0.1:
        raise RuntimeError(f"Volume inesperado: {len(rows)} válidos, {skipped} excluídos.")

    with open("chatgpt.csv", "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, quoting=csv.QUOTE_ALL)
        writer.writerow(COLUMNS)
        writer.writerows(rows)

    print(f"OK: {len(rows)} produtos gravados em chatgpt.csv ({skipped} excluídos).")


if __name__ == "__main__":
    main()
