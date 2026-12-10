# Medicine price comparison (Bangladesh)

Compares old medicine prices (archived MedEx pages on the Wayback Machine) with current prices
on MedEx (medex.com.bd) and Arogga (arogga.com). Prices are in BDT (৳).

Medicines: see `medicine_list.md` (30 items). All 30 are covered by `scripts/fetch_prices.py`.

## Files

Every price keeps the link it came from: original MedEx URL, Wayback snapshot URL (old prices),
live MedEx URL (current price) and Arogga product URL.

- `medicine_price_comparison.csv`: one row per product and price type: oldest archived price, current MedEx
  price, change, and Arogga MRP / selling price / stock, each with its source link.
- `medicine_price_history.csv`: the earliest Wayback snapshot of each year plus today's live MedEx price.
- `medicine_prices.csv`: one row per product (latest Wayback snapshot, or the live MedEx page when there is
  no snapshot yet), plus a NOT FOUND row for each brand that is not on MedEx, with the closest local name.
- `data/wayback_snapshots.csv`: every Wayback snapshot parsed so far (the source of all old prices).
- `scripts/brands.py`: which brands, forms and strengths to look up for each item.
- `scripts/fetch_prices.py`: rebuilds all of the above.

## Running

```
python3 scripts/fetch_prices.py                 # Wayback + live MedEx + Arogga, all items
python3 scripts/fetch_prices.py --no-wayback    # skip the Wayback Machine (reuse data/wayback_snapshots.csv)
python3 scripts/fetch_prices.py --items 6-10    # only some items; other items' rows are kept
```

Python 3 standard library only. A Wayback run only fetches snapshots that are not in
`data/wayback_snapshots.csv` yet, so reruns are quick. Wayback requests are spaced 8 seconds apart, with
back-offs of 30 / 90 / 180 s after errors; after 3 failed requests in a row the run carries on without
the Wayback Machine. Raw Wayback responses are cached in `.cache/` (not committed).

Status (10 Dec 2026): all 30 items done. 72 of 88 products have an archived old price (218 Wayback snapshots, run from a Mac because the archive blocks the cloud session); 32 products rose in price. `report.html` shows everything with links (build it with `python3 scripts/make_report.py`).

## Method

1. **Find MedEx pages.** MedEx search (`https://medex.com.bd/search?search=<brand>`, all result pages).
   Keep results whose name is exactly the brand (or a variant named in `scripts/brands.py`), with the
   strengths named in the list, otherwise every tablet/capsule strength (every form for insulin,
   erythropoietin). Check the generic on the brand page. A brand whose MedEx generic is a different drug
   (Omet, Trimax, Taxim) or that is missing is recorded as NOT FOUND, with the closest name from the
   generic's MedEx brand list (`https://medex.com.bd/generics/<id>/<slug>/brand-names`).
   Exception kept from the first pass: Flexi is listed under Ibuprofen but is Aceclofenac on MedEx.
2. **Old prices.** Wayback CDX for `medex.com.bd/brands/<id>/` (prefix; `?ref=` and `/bn` variants and other
   ids skipped); earliest snapshot of each year plus the latest snapshot; fetch
   `https://web.archive.org/web/<ts>id_/<url>` (may be gzip). Link in CSVs as `https://web.archive.org/web/<ts>/<url>`.
3. **Current MedEx price.** Live brand page (slugs change, e.g. `-xr-tablet`, `-ec-capsule`; follow redirects).
4. **Parse prices** from page text: `Unit Price: ৳ X (A x B: ৳ Y) Strip Price: ৳ Z`, or pack prices such as
   `60 ml bottle: ৳ 35.00` and `3 ml flexpen: ৳ 615.00 (5's pack: ৳ 3,075.00)` (same size in several flavours kept once).
5. **Arogga.** `https://api.arogga.com/general/v3/search?_search=<brand>&_perPage=50`; match on brand name,
   dosage form, strength and (for bottles / vials / pens) pack size. Per-unit MRP is `pv[0].pv_mrp`, selling
   price `pv[0].pv_b2c_discounted_price`, stock `pv[0].pv_stock_status`.
   Product page: `https://www.arogga.com/product/<p_id>/<slug>`.

## Brands not on MedEx (38)

Brufen, Ibu (2); Ketorol (3); Nipo (4); Esmo (6); Rabet (7); Dompack (8); Omet, Glucophage (9); Januvia (11);
Amlod, Norvasc, Amlocal (13); Losacad, Telmisan, Micardis (14); Atorva, Lipitor (15); Plavix (16); Concor (17);
Zithromax, Azith, Trimax (18); Tavanic (19); Taxim, Zinnat (20); Augmentin, Moxiclav (21); Singulair (22);
Ventolin, Symbicort, Seroflo (23); Sertil (26); Epokine (27); ORSaline-N (28); Osteocal (29); Fecum, Neurobion (30).
Many are international brand names not sold under that name in Bangladesh, or misspellings of local
brands (e.g. Losacad → Losacard, Telmisan → Telmisat, Atorva → Atova). See `medicine_prices.csv` notes.
