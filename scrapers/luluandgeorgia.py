"""
Lulu & Georgia scraper.

Lulu & Georgia is a Shopify store; we use the products.json API.
"""

from __future__ import annotations

import json
import re
from typing import Any
from urllib.parse import urljoin

from bs4 import Tag, BeautifulSoup
from playwright.async_api import Page

from scrapers.base_scraper import BaseScraper, _text
from utils.delays import async_page_delay


class LuluAndGeorgiaScraper(BaseScraper):
    RETAILER_KEY = "luluandgeorgia"
    BASE_URL = "https://www.luluandgeorgia.com"

    CATEGORIES: dict[str, str] = {
        "Rugs": "https://www.luluandgeorgia.com/collections/rugs",
    }

    _JSON_ENDPOINT = "{collection_url}/products.json?limit=250&page={page}"

    async def scrape_category(
        self,
        page: Page,
        category: str,
        start_url: str,
    ) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        pnum = 1

        while True:
            api_url = self._JSON_ENDPOINT.format(
                collection_url=start_url.rstrip("/"),
                page=pnum,
            )
            try:
                await page.goto(api_url, wait_until="domcontentloaded")
                raw = await page.inner_text("body")
                data = json.loads(raw)
                products = data.get("products", [])
            except Exception as exc:  # noqa: BLE001
                self.logger.warning("Shopify API failed: %s", exc)
                break

            if not products:
                break

            for item in products:
                results.append(self._parse_shopify_item(item, category))

            if len(products) < 250:
                break
            pnum += 1
            await async_page_delay()

        return results or await super().scrape_category(page, category, start_url)

    # ── Material keyword sets ─────────────────────────────────────────────────
    _MAT_KEYWORDS = {
        "wool", "cotton", "jute", "sisal", "polyester", "viscose", "silk",
        "nylon", "polypropylene", "acrylic", "chenille", "linen", "bamboo",
        "seagrass", "leather", "recycled", "hemp", "rayon", "tencel",
    }
    _CONST_MAP = [
        ("hand-knotted",  ["hand-knotted", "hand knotted"]),
        ("hand-tufted",   ["hand-tufted",  "hand tufted"]),
        ("handwoven",     ["handwoven",    "hand-woven", "hand woven"]),
        ("flatweave",     ["flatweave",    "flat weave"]),
        ("power-loomed",  ["power-loomed", "power loomed"]),
        ("machine-made",  ["machine-made", "machine made"]),
        ("hand-loomed",   ["hand-loomed",  "hand loomed"]),
    ]

    def _parse_shopify_item(self, item: dict, category: str) -> dict[str, Any]:
        handle = item.get("handle", "")
        product_url = f"{self.BASE_URL}/products/{handle}" if handle else ""
        title = item.get("title", "")

        variants = item.get("variants", [])
        options = {opt["name"].lower(): opt["values"] for opt in item.get("options", [])}
        tags = [t.lower().strip() for t in item.get("tags", [])]

        # ── Price ─────────────────────────────────────────────────────────────
        price_first = str(variants[0].get("price", "")) if variants else ""
        # Collect only prices >= $25 to exclude size-number variants (2, 5, 8, 9…)
        rug_prices: list[float] = []
        for v in variants:
            try:
                p = float(v.get("price") or 0)
                if p >= 25:
                    rug_prices.append(p)
            except (ValueError, TypeError):
                pass
        price_low  = str(int(min(rug_prices))) if rug_prices else price_first
        price_high = str(int(max(rug_prices))) if rug_prices else price_first

        # ── Colors ────────────────────────────────────────────────────────────
        color_values = options.get("color", options.get("colour", []))
        color = ", ".join(color_values)
        # If no Color option, try to find color in tags (e.g. "blue", "ivory")
        if not color:
            color_tag_hits = [
                t for t in tags
                if any(c in t for c in [
                    "ivory", "beige", "cream", "grey", "gray", "blue", "green",
                    "red", "rust", "pink", "black", "white", "brown", "navy",
                    "sage", "olive", "terracotta", "natural", "multi",
                ])
            ]
            color = ", ".join(t.replace("-", " ").title() for t in color_tag_hits)

        # ── Parse body_html ───────────────────────────────────────────────────
        material = ""
        country_of_origin = ""
        construction = ""

        body = item.get("body_html", "")
        if body:
            soup = BeautifulSoup(body, "lxml")
            all_text = soup.get_text(" ", strip=True)

            # Material: percentage composition first (e.g. "80% Wool, 20% Cotton")
            pct = re.search(
                r"(\d{1,3}%\s*[A-Za-z]+(?:[,/;\s]+\d{1,3}%\s*[A-Za-z]+)*)",
                all_text,
            )
            if pct:
                material = pct.group(1).strip()
            else:
                # Key-value style: "Material: Wool" / "Pile: ..."
                kv = re.search(
                    r"(?:material|fabric|pile|fiber|fibre|content)[:\s]+([A-Za-z][A-Za-z ,&/\-]{2,80}?)(?:[.\n]|$)",
                    all_text,
                    re.IGNORECASE,
                )
                if kv:
                    material = kv.group(1).strip()
                else:
                    # Scan short elements containing material keywords
                    for el in soup.find_all(["li", "p", "td", "span", "div"]):
                        txt = el.get_text(" ", strip=True)
                        if 3 < len(txt) < 200 and any(k in txt.lower() for k in self._MAT_KEYWORDS):
                            material = txt
                            break

            # Country of origin
            coo = re.search(
                r"(?:made\s+in|country\s+of\s+origin|origin)[:\s]+([A-Za-z ]{3,30}?)(?:[.,\n]|$)",
                all_text,
                re.IGNORECASE,
            )
            if coo:
                country_of_origin = coo.group(1).strip()

            # Construction from body text
            low_text = all_text.lower()
            for label, kws in self._CONST_MAP:
                if any(k in low_text for k in kws):
                    construction = label
                    break

        # ── Fall back to product tags ─────────────────────────────────────────
        if not material:
            for tag in tags:
                if any(m in tag for m in self._MAT_KEYWORDS):
                    material = re.sub(r"[-_]", " ", tag).title()
                    break

        if not construction:
            const_set = {label for label, _ in self._CONST_MAP}
            for tag in tags:
                norm = tag.replace(" ", "-")
                if norm in const_set or tag in const_set:
                    construction = norm
                    break

        return {
            "retailer":              self.RETAILER_KEY,
            "product_name":          title,
            "product_url":           product_url,
            "category":              category,
            "price":                 price_first,
            "material":              material,
            "color":                 color,
            "availability":          "In Stock" if any(v.get("available") for v in variants) else "Out of Stock",
            # Pre-computed pass-throughs consumed by _to_target_record()
            "_construction":         construction,
            "_country_of_origin":    country_of_origin,
            "_price_range_low":      price_low,
            "_price_range_high":     price_high,
            "_tags":                 tags,
        }

    def parse_product(
        self,
        card: Tag,
        category: str,
        base_url: str = "",
    ) -> dict[str, Any]:
        sel = self.selectors

        name_el  = card.select_one(sel.get("product_name", "p.product-card__name"))
        price_el = card.select_one(sel.get("price", "span.product-card__price"))
        color_el = card.select_one(sel.get("color", "div.option-value--selected"))
        avail_el = card.select_one(sel.get("availability", "span.availability-label"))

        anchor = card.find("a", href=True)
        href = anchor["href"].strip() if anchor else ""
        product_url = href if href.startswith("http") else urljoin(self.BASE_URL, href)

        return {
            "retailer":     self.RETAILER_KEY,
            "product_name": _text(name_el),
            "product_url":  product_url,
            "category":     category,
            "price":        _text(price_el),
            "material":     "",
            "color":        _text(color_el),
            "availability": _text(avail_el),
        }

    async def parse_product_detail(
        self,
        page: Page,
        product: dict[str, Any],
    ) -> dict[str, Any]:
        """
        Visit the detail page and extract material, construction, color, style from Details section.
        """
        url = product.get("product_url", "")
        if not url:
            return product

        try:
            html = await self.goto(page, url)
            soup = BeautifulSoup(html, "lxml")

            # ── Extract from Details section (key: value format) ────────────
            material_raw = ""
            construction_raw = ""
            color_raw = product.get("color", "")

            # Look for "Details" heading and the following content
            main_text = soup.get_text(" ", strip=True)
            
            # Try to extract material from "content:" or "material:" lines
            mat_match = re.search(
                r"(?:content|material)\s*:\s*([^.\n]{10,200}?)(?:\n|content|material|construction|care)",
                main_text,
                re.IGNORECASE
            )
            if mat_match:
                material_raw = mat_match.group(1).strip()
                # Clean up - remove "and" at boundaries and truncations
                material_raw = re.sub(r"\s+and\s*$", "", material_raw, flags=re.IGNORECASE)
                # Limit to reasonable length
                if len(material_raw) > 150:
                    material_raw = material_raw[:150].rsplit(" ", 1)[0]

            # Extract construction details
            const_match = re.search(
                r"construction\s*(?:details)?\s*:\s*([^.\n]{10,100}?)\s*(?:offer|allows|(?:made|hand|power))",
                main_text,
                re.IGNORECASE
            )
            if not const_match:
                const_match = re.search(
                    r"construction\s*(?:details)?\s*:\s*([^.\n]{5,80}?)(?:\s|\.|\n)",
                    main_text,
                    re.IGNORECASE
                )
            if const_match:
                const_text = const_match.group(1).strip()
                # Find construction type in the matched text
                for label, kws in self._CONST_MAP:
                    if any(k in const_text.lower() for k in kws):
                        construction_raw = label
                        break

            # Extract color from images and description text
            if not color_raw:
                for img in soup.find_all("img", alt=True):
                    alt = img.get("alt", "").lower()
                    # Look for color keywords in alt text
                    color_keywords = [
                        "ivory", "cream", "beige", "grey", "gray", "blue", "navy",
                        "green", "sage", "olive", "red", "rust", "burgundy", "pink",
                        "black", "white", "brown", "tan", "natural", "light", "dark",
                        "distressed", "multi", "blush", "charcoal", "slate"
                    ]
                    if any(c in alt for c in color_keywords):
                        # Try to extract color name
                        color_match = re.search(
                            r"(?:ivory|cream|beige|grey|gray|blue|navy|green|sage|olive|red|rust|burgundy|pink|black|white|brown|tan|natural|light|dark|distressed|multi|blush|charcoal|slate)(?:\s+[a-z\-]+)?",
                            alt,
                            re.IGNORECASE
                        )
                        if color_match:
                            color_raw = color_match.group(0).title()
                            if color_raw:
                                break

            # ── Extract style from description ────────────────────────────
            style_raw = ""
            desc_section = soup.find_all(["p", "div"])
            full_desc = " ".join(el.get_text(" ", strip=True) for el in desc_section[:5])
            full_desc_lower = full_desc.lower()

            style_rules = [
                ("Traditional", ["traditional", "persian", "vintage", "distressed"]),
                ("Contemporary", ["modern", "contemporary", "minimalist"]),
                ("Geometric", ["geometric", "diamond", "chevron", "pattern"]),
                ("Botanical/Floral", ["floral", "botanical", "botanical", "flower"]),
                ("Natural", ["jute", "sisal", "natural", "organic"]),
                ("Moroccan/Tribal", ["moroccan", "tribal", "berber", "kilim"]),
                ("Solid/Textured", ["solid", "textured", "texture", "neutral"]),
                ("Striped", ["striped", "stripe"]),
            ]

            for style_label, keywords in style_rules:
                if any(k in full_desc_lower for k in keywords):
                    style_raw = style_label
                    break

            # Update product with scraped values
            if material_raw:
                product["material"] = material_raw
            if construction_raw:
                product["_construction"] = construction_raw
            if color_raw:
                product["color"] = color_raw
            if style_raw:
                product["_style_hint"] = style_raw

            return product
        except Exception as exc:  # noqa: BLE001
            self.logger.debug("parse_product_detail error for %s: %s", url, exc)
            return product
