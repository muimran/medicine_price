# Medicine price comparison (Bangladesh)

Compares old medicine prices (archived MedEx pages on the Wayback Machine) with current prices
on MedEx (medex.com.bd) and Arogga (arogga.com). Prices are in BDT (৳).

Medicines: see `medicine_list.md`. Items 1–5 are done; items 6–30 are still to do.

## Files

- `medicine_price_comparison.csv`: one row per product: oldest archived price, current MedEx price,
  change, and Arogga MRP / selling price / stock, each with its source link.
- `medicine_price_history.csv`: every yearly Wayback snapshot price plus today's live MedEx price.
- `medicine_prices.csv`: first pass (latest snapshot per product), including brands not found on MedEx.

## Method (used for items 1–5)

1. **Find MedEx pages.** Wayback CDX API, e.g.
   `https://web.archive.org/cdx/search/cdx?url=medex.com.bd/brands/&matchType=prefix&filter=original:.*napa.*&collapse=urlkey`.
   Brand pages look like `https://medex.com.bd/brands/<id>/<slug>`. Check the generic name on the page
   (Flexi turned out to be Aceclofenac). If a brand is missing, check the generic's brand list
   (`https://medex.com.bd/generics/<id>/<slug>/brand-names`) and record it as NOT FOUND with the closest name.
   Beware: a prefix like `brands/2/` also matches `brands/2xxxx`; filter on `original` with `/brands/<id>/`.
2. **Old prices.** CDX with `collapse=timestamp:4` (one per year), skip `?ref=` and `/bn` variants, fetch
   `https://web.archive.org/web/<ts>id_/<url>` (may be gzip). Link in CSVs as `https://web.archive.org/web/<ts>/<url>`.
3. **Current MedEx price.** Fetch the live brand page (slugs change, e.g. `-xr-tablet`, `-ec-capsule`; follow redirects).
4. **Parse prices** from page text: `Unit Price: ৳ X (A x B: ৳ Y) Strip Price: ৳ Z`, or `60 ml bottle: ৳ 35.00` for syrups.
5. **Arogga.** `https://api.arogga.com/general/v3/search?_search=<name>&_perPage=50`; per-unit MRP is
   `pv[0].pv_mrp`, selling price `pv[0].pv_b2c_discounted_price`, stock `pv[0].pv_stock_status`.
   Product page: `https://www.arogga.com/product/<p_id>` (redirects to the full slug URL).

The Wayback Machine rate-limits: space requests a few seconds apart and retry after "Temporarily Offline" / 503.
