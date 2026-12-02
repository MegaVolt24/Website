#!/usr/bin/env python3
"""Собирает data/products.js для сайта МегаВольт24 из catalog_products_priced.jsonl."""

import json
import re
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SOURCE = Path("/home/kitty/Documents/Parse/catalog_products_priced.jsonl")
OUTPUT = ROOT / "data" / "products.js"
MAX_IMAGES = 8
DISCOUNT_FACTOR = 0.8
SILENT_REDUCTION = 0.9
FALLBACK_BYN_PER_RUB = 0.036621


def clean(value):
    if value is None:
        return ""
    return " ".join(str(value).split())


def fetch_byn_rate():
    url = "https://api.nbrb.by/exrates/rates/RUB?parammode=2"
    try:
        with urllib.request.urlopen(url, timeout=15) as response:
            data = json.load(response)
        rate = float(data["Cur_OfficialRate"]) / float(data["Cur_Scale"])
        return rate, clean(data.get("Date", ""))[:10]
    except Exception:
        return FALLBACK_BYN_PER_RUB, ""


def main():
    source = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_SOURCE
    if not source.exists():
        raise SystemExit(f"Не найден файл каталога: {source}")

    byn_rate, rate_date = fetch_byn_rate()
    products = []
    seen = set()

    with source.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)

            sku = clean(row.get("sku"))
            title = clean(row.get("title"))
            if not title:
                continue

            key = (sku, title)
            if key in seen:
                continue
            seen.add(key)

            path = [clean(p) for p in (row.get("category_path") or []) if clean(p)]
            category = path[1] if len(path) > 1 else "Прочий инструмент"
            subcategory = path[2] if len(path) > 2 else ""

            images = []
            for url in row.get("images") or []:
                url = clean(url)
                if url and url not in images:
                    images.append(url)
                if len(images) >= MAX_IMAGES:
                    break

            specs = {}
            for name, value in (row.get("specs") or {}).items():
                name, value = clean(name), clean(value)
                if name and value:
                    specs[name] = value

            price = row.get("price")
            try:
                price = float(price)
            except (TypeError, ValueError):
                continue
            availability = clean(row.get("availability")) or "Уточняйте"
            if availability.lower().replace("ё", "е") == "привезем":
                availability = "В наличии"

            old_price = round(price * SILENT_REDUCTION)
            new_price = round(old_price * DISCOUNT_FACTOR)
            if new_price >= old_price:
                old_price = None

            products.append(
                {
                    "id": clean(row.get("product_id")) or sku or str(len(products)),
                    "sku": sku,
                    "title": title,
                    "price": new_price,
                    "oldPrice": old_price,
                    "availability": availability,
                    "brand": clean(row.get("brand")) or "Без бренда",
                    "category": category,
                    "subcategory": subcategory,
                    "images": images,
                    "specs": specs,
                    "description": clean(row.get("description")),
                }
            )

    products.sort(key=lambda item: (item["category"], item["subcategory"], item["brand"], item["title"]))

    payload = {
        "generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "count": len(products),
        "bynPerRub": round(byn_rate, 6),
        "rateDate": rate_date,
        "products": products,
    }

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", encoding="utf-8") as fh:
        fh.write("window.MEGAVOLT_DATA=")
        json.dump(payload, fh, ensure_ascii=False, separators=(",", ":"))
        fh.write(";\n")

    version = str(int(datetime.now(timezone.utc).timestamp()))
    index_path = ROOT / "index.html"
    index_html = index_path.read_text(encoding="utf-8")
    for asset in ("assets/style.css", "assets/app.js", "data/products.js"):
        index_html = re.sub(
            re.escape(asset) + r'(?:\?v=[^"]*)?',
            f"{asset}?v={version}",
            index_html,
        )
    index_path.write_text(index_html, encoding="utf-8")

    size_mb = OUTPUT.stat().st_size / 1024 / 1024
    print(f"Готово: {len(products)} товаров -> {OUTPUT} ({size_mb:.1f} МБ)")
    print(f"Курс НБРБ: 1 RUB = {byn_rate:.6f} BYN ({rate_date})")


if __name__ == "__main__":
    main()
