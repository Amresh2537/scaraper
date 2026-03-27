"""
CSS / XPath selectors for every supported retailer.

Each entry is a dict consumed by the corresponding scraper module.
Keys that any scraper may look up:

  product_card       – repeated element wrapping one product tile on a listing page
  product_name       – product title text
  price              – current / sale price
  original_price     – before-sale price (optional)
  color              – colour swatch label or text node
  material           – material description (may be on detail page)
  availability       – in-stock / out-of-stock indicator
  next_page          – "next page" button / anchor
  detail_*           – selectors used only on the product detail page
"""

SELECTORS: dict[str, dict[str, str]] = {

    # ── West Elm ─────────────────────────────────────────────────────────────
    "westelm": {
        "product_card":       "div.product-summary-v2",
        "product_name":       "span.product-name",
        "price":              "span.price-formatted",
        "color":              "span.color-name",
        "availability":       "span.inventory-message",
        "next_page":          "a.next-page",
        "detail_material":    "div.callout-content p",
        "detail_color":       "button.color-swatch[aria-checked='true']",
        "detail_availability":"span.inventory-message",
    },

    # ── Crate & Barrel ────────────────────────────────────────────────────────
    "crateandbarrel": {
        "product_card":       "div.product-component",
        "product_name":       "p.product-title",
        "price":              "span.sale-price, span.regular-price",
        "color":              "div.color-label",
        "availability":       "span.availability-message",
        "next_page":          "a[aria-label='Next Page']",
        "detail_material":    "div.product-description-wrapper",
        "detail_availability":"div.fulfillment-messaging",
    },

    # ── Article ───────────────────────────────────────────────────────────────
    "article": {
        "product_card":       "div[data-testid='product-card']",
        "product_name":       "p[data-testid='product-name']",
        "price":              "span[data-testid='price']",
        "color":              "span[data-testid='color-name']",
        "availability":       "span[data-testid='availability']",
        "next_page":          "button[aria-label='Next page']",
        "detail_material":    "div[data-testid='product-details'] li",
        "detail_color":       "button[data-testid='color-swatch'][aria-pressed='true']",
    },

    # ── H&M ───────────────────────────────────────────────────────────────────
    "hm": {
        "product_card":       "[data-articlecode], li.product-item",
        "product_name":       "a.item-heading, h2.item-heading a, a[href*='/productpage.']",
        "price":              "span.price.regular, span.price.sale, span.item-price",
        "color":              "[data-testid='itemColorName'], span.item-color, a.item-heading + span",
        "availability":       "span.availability",
        "next_page":          "a.pagination__next, a.load-more",
        "detail_material":    "div.details-attributes-list-item",
        "detail_color":       "span.color-attribute",
        "detail_availability":"div.availability-message",
    },

    # ── John Lewis ────────────────────────────────────────────────────────────
    "johnlewis": {
        "product_card":       "li[data-testid='product-card']",
        "product_name":       "span[data-testid='product-title']",
        "price":              "span[data-testid='price']",
        "color":              "span[data-testid='colour']",
        "availability":       "p[data-testid='stock-availability']",
        "next_page":          "a[data-testid='pagination-next']",
        "detail_material":    "div[data-testid='product-description']",
        "detail_availability":"p[data-testid='stock-availability']",
    },

    # ── Zara ──────────────────────────────────────────────────────────────────
    "zara": {
        "product_card":       "li.product-grid-product",
        "product_name":       "a.product-grid-product-info__name",
        "price":              "span.money-amount__main",
        "color":              "p.product-grid-product-info__color",
        "availability":       "span.product-availability",
        "next_page":          "button[aria-label='Next page']",
        "detail_material":    "div.expandable-text__inner-html p",
        "detail_color":       "p.product-color__name",
        "detail_availability":"div.product-detail-extra-detail",
    },

    # ── Serena & Lily ─────────────────────────────────────────────────────────
    "serenaandlily": {
        "product_card":       "div.product-item",
        "product_name":       "a.product-item__title",
        "price":              "span.product-item__price",
        "color":              "div.swatch-label",
        "availability":       "span.availability",
        "next_page":          "a[rel='next']",
        "detail_material":    "div.product-single__description",
        "detail_availability":"div.product-availability",
    },

    # ── Room & Board ──────────────────────────────────────────────────────────
    "roomandboard": {
        "product_card":       "div.product-card",
        "product_name":       "h2.product-card__name",
        "price":              "span.product-card__price",
        "color":              "span.swatch-name",
        "availability":       "span.availability-badge",
        "next_page":          "a.pagination-next",
        "detail_material":    "div.product-tab__content--details",
        "detail_availability":"div.product-inventory-msg",
    },

    # ── Lulu & Georgia ────────────────────────────────────────────────────────
    "luluandgeorgia": {
        "product_card":       "div.product-card",
        "product_name":       "p.product-card__name",
        "price":              "span.product-card__price",
        "color":              "div.option-value--selected",
        "availability":       "span.availability-label",
        "next_page":          "a.pagination__next",
        "detail_material":    "div.product__description ul li",
        "detail_availability":"div.product-inventory",
    },

    # ── AllModern ─────────────────────────────────────────────────────────────
    "allmodern": {
        "product_card":       "div[data-testid='product-card']",
        "product_name":       "div[data-testid='product-card-name']",
        "price":              "span[data-testid='sale-price'], span[data-testid='regular-price']",
        "color":              "span[data-testid='color-option-label']",
        "availability":       "span[data-testid='availability']",
        "next_page":          "a[data-testid='pagination-next']",
        "detail_material":    "div[data-testid='product-overview']",
        "detail_availability":"div[data-testid='fulfillment-section']",
    },

    # ── Birch Lane ────────────────────────────────────────────────────────────
    "birchlane": {
        "product_card":       "div[data-testid='product-card']",
        "product_name":       "div[data-testid='product-card-name']",
        "price":              "span[data-testid='sale-price'], span[data-testid='regular-price']",
        "color":              "span[data-testid='color-option-label']",
        "availability":       "span[data-testid='availability']",
        "next_page":          "a[data-testid='pagination-next']",
        "detail_material":    "div[data-testid='product-overview']",
        "detail_availability":"div[data-testid='fulfillment-section']",
    },

    # ── World Market ──────────────────────────────────────────────────────────
    "worldmarket": {
        "product_card":       "li.product",
        "product_name":       "a.product-name",
        "price":              "span.price",
        "color":              "span.color-swatch-label",
        "availability":       "p.availability",
        "next_page":          "a.next-page",
        "detail_material":    "div.product-description",
        "detail_availability":"div.availability",
    },

    # ── Anthropologie ─────────────────────────────────────────────────────────
    "anthropologie": {
        "product_card":       "li[data-test='product-grid-item']",
        "product_name":       "p[data-test='product-name']",
        "price":              "div[data-test='product-price']",
        "color":              "span[data-test='color-name']",
        "availability":       "span[data-test='availability']",
        "next_page":          "a[aria-label='next page']",
        "detail_material":    "div[data-test='product-description']",
        "detail_color":       "span[data-test='selected-color']",
        "detail_availability":"span[data-test='inventory-message']",
    },

    # ── Next ──────────────────────────────────────────────────────────────────
    "next": {
        "product_card":       "article[data-testid='product-listing']",
        "product_name":       "h3[data-testid='product-title']",
        "price":              "span[data-testid='product-price']",
        "color":              "span[data-testid='colour']",
        "availability":       "span[data-testid='delivery-options']",
        "next_page":          "a[data-testid='next-page']",
        "detail_material":    "div[data-testid='product-info']",
        "detail_color":       "span[data-testid='selected-colour']",
        "detail_availability":"div[data-testid='availability-message']",
    },
}
