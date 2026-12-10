#!/usr/bin/env python3
"""Build report.html from the three CSVs (run after fetch_prices.py).

    python3 scripts/make_report.py
"""
import csv
import html
import os
import re
from collections import OrderedDict, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(name):
    with open(os.path.join(ROOT, name), newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def e(s):
    return html.escape(str(s or ""))


def link(text, url):
    return f'<a href="{e(url)}" target="_blank" rel="noopener">{e(text)}</a>' if url else e(text)


def money(v):
    return f"৳{float(v):,.2f}" if v not in ("", None) else ""


def main():
    comparison, history, prices = read("medicine_price_comparison.csv"), read("medicine_price_history.csv"), read(
        "medicine_prices.csv")
    items = OrderedDict()
    for line in open(os.path.join(ROOT, "medicine_list.md"), encoding="utf-8"):
        m = re.match(r"^(\d+)\. (.+?):", line)
        if m:
            items[int(m.group(1))] = m.group(2)

    hist = defaultdict(list)
    for r in history:
        key = (r["item_no"], r["brand"], "per tablet/capsule" if r["price_type"] == "unit" else r["price_type"])
        if not any(h["date"] == r["date"] and h["source"] == r["source"] for h in hist[key]):
            hist[key].append(r)
    notfound = defaultdict(list)
    for r in prices:
        if r["note"].startswith("NOT FOUND"):
            notfound[r["item_no"]].append(r)
    by_item = defaultdict(list)
    for r in comparison:
        by_item[r["item_no"]].append(r)

    with_old = [r for r in comparison if r["old_price_bdt"]]
    changed = sorted((r for r in with_old if abs(float(r["change_bdt"] or 0)) >= 0.005),
                     key=lambda r: -float(r["change_bdt"]) / float(r["old_price_bdt"]))
    checked = max((r["medex_current_checked_date"] for r in comparison), default="")

    out = []
    w = out.append
    w(f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Medicine prices in Bangladesh: then and now</title>
<meta name="claude:search" content="A report comparing past and current prices of 30 common medicines in Bangladesh. Old prices come from archived MedEx pages; current prices come from MedEx and Arogga, each linked to its source. A table of price changes with shaded rises, then expandable sections per medicine.">
<style>
:root{{--ink:#1d2433;--muted:#5d6678;--line:#e3e6ec;--bg:#f7f8fa;--up:#b42318;--upbg:#fef3f2;--ok:#067647;--nf:#8a6d00}}
*{{box-sizing:border-box}} body{{margin:0;font:15px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;color:var(--ink);background:var(--bg)}}
main{{max-width:1180px;margin:0 auto;padding:32px 20px 64px}} h1{{font-size:28px;margin:0 0 4px}} h2{{font-size:19px;margin:36px 0 10px}}
.sub{{color:var(--muted);margin:0 0 24px}} .tiles{{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px}}
.tile{{background:#fff;border:1px solid var(--line);border-radius:10px;padding:14px 16px}} .tile b{{display:block;font-size:26px}} .tile span{{color:var(--muted);font-size:13px}}
table{{width:100%;border-collapse:collapse;background:#fff;border:1px solid var(--line);border-radius:10px;overflow:hidden;font-size:14px}}
th,td{{padding:8px 10px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}} th{{background:#fbfbfc;font-weight:600;color:var(--muted);font-size:12.5px;text-transform:uppercase;letter-spacing:.03em}}
td.n{{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}} tr:last-child td{{border-bottom:0}}
.up{{color:var(--up);font-weight:600}} tr.rise td{{background:var(--upbg)}} .no{{color:var(--muted)}} .stock-no{{color:var(--up)}}
.hist{{font-size:12.5px;color:var(--muted)}} .hist a{{color:inherit}} a{{color:#175cd3;text-decoration:none}} a:hover{{text-decoration:underline}}
details{{background:#fff;border:1px solid var(--line);border-radius:10px;margin:10px 0;padding:0 14px}} summary{{cursor:pointer;padding:12px 0;font-weight:600}}
details table{{border:0;border-radius:0;margin-bottom:12px}} .nf{{font-size:13px;color:var(--nf);margin:4px 0 12px}} .nf li{{margin:2px 0}}
.note{{font-size:13px;color:var(--muted)}}
</style></head><body><main>
<h1>Medicine prices in Bangladesh: then and now</h1>
<p class="sub">This page compares what common medicines cost in Bangladesh in the past with what they cost today.
Old prices come from saved copies of the MedEx medicine directory on the Internet Archive (Wayback Machine). Today's prices
come from MedEx and the online pharmacy Arogga, checked on {e(checked)}. The list covers 30 everyday medicines, such as
paracetamol, diabetes medicines and insulin. Shaded rows are medicines that now cost more. Every price links to where it came
from, so you can check it yourself. Prices are in taka, per tablet or per pack.</p>
<h2>Price changes</h2>""")
    if changed:
        w("<table><tr><th>Item</th><th>Product</th><th>Price for</th><th class=n>Old price</th><th class=n>MedEx today</th>"
          "<th class=n>Change</th><th class=n>Arogga MRP</th></tr>")
        for r in changed:
            w(f"<tr class=rise><td>{e(r['item_no'])}</td><td>{e(r['brand'])}</td><td>{e(r['price_type'])}</td>"
              f"<td class=n>{link(money(r['old_price_bdt']), r['old_wayback_url'])}<br><span class=note>{e(r['old_price_date'])}</span></td>"
              f"<td class=n>{link(money(r['medex_current_price_bdt']), r['medex_current_medex_url'])}</td>"
              f"<td class='n up'>+{money(r['change_bdt'])[1:]} ({e(r['change_pct'])})</td>"
              f"<td class=n>{link(money(r['arogga_mrp_bdt']), r['arogga_url'])}</td></tr>")
        w("</table>")
    else:
        w("<p class=note>No price changes found yet.</p>")
    w("<h2>All medicines</h2><p class=note>Click an item to open it. Shaded rows changed price.</p>")
    for no, name in items.items():
        rows, nf = by_item.get(str(no), []), notfound.get(str(no), [])
        nch = sum(1 for r in rows if r["old_price_bdt"] and abs(float(r["change_bdt"] or 0)) >= 0.005)
        tag = f" · <span class=up>{nch} price change{'s' if nch > 1 else ''}</span>" if nch else ""
        w(f"<details{' open' if nch else ''}><summary>{no}. {e(name)} <span class=note>({len(rows)} products"
          f"{', ' + str(len(nf)) + ' not on MedEx' if nf else ''})</span>{tag}</summary>")
        if rows:
            w("<table><tr><th>Product</th><th>Price for</th><th class=n>Oldest archived</th><th class=n>MedEx today</th>"
              "<th class=n>Change</th><th class=n>Arogga MRP / selling</th><th>Arogga stock</th><th>Price history</th></tr>")
            for r in rows:
                rise = r["old_price_bdt"] and abs(float(r["change_bdt"] or 0)) >= 0.005
                old = (f"{link(money(r['old_price_bdt']), r['old_wayback_url'])}<br><span class=note>{e(r['old_price_date'])}</span>"
                       if r["old_price_bdt"] else "<span class=no>none yet</span>")
                ch = (f"<span class=up>+{money(r['change_bdt'])[1:]} ({e(r['change_pct'])})</span>" if rise
                      else ("no change" if r["old_price_bdt"] else ""))
                ar = (f"{link(money(r['arogga_mrp_bdt']), r['arogga_url'])} / {money(r['arogga_selling_price_bdt'])}"
                      if r["arogga_mrp_bdt"] else "<span class=no>not listed</span>")
                st = r["arogga_in_stock"]
                stc = "stock-no" if st.startswith("no") else ("no" if st == "not listed" else "")
                hs = hist.get((r["item_no"], r["brand"], r["price_type"]), [])
                hh = " → ".join(link(f"{h['date'][:4] if h['source'] == 'wayback' else 'now'} {money(h['price_bdt'])}",
                                     h["wayback_url"] or h["original_medex_url"]) for h in hs)
                w(f"<tr{' class=rise' if rise else ''}><td>{e(r['brand'])}</td><td>{e(r['price_type'])}</td><td class=n>{old}</td>"
                  f"<td class=n>{link(money(r['medex_current_price_bdt']), r['medex_current_medex_url'])}</td><td class=n>{ch}</td>"
                  f"<td class=n>{ar}</td><td class='{stc}'>{e(st if st != 'not listed' else '')}</td><td class=hist>{hh}</td></tr>")
            w("</table>")
        if nf:
            w("<ul class=nf>" + "".join(
                f"<li><b>{e(r['brand'])}</b>: {e(r['note'].replace('NOT FOUND: ', ''))} ({link('MedEx list', r['medex_url'])})</li>"
                for r in nf) + "</ul>")
        w("</details>")
    w("<p class=note>Prices in Bangladeshi taka (৳). Tablets and capsules: price per unit. Liquids and injections: price per pack. "
      "Built by scripts/make_report.py from the CSVs in this repository.</p></main></body></html>")
    with open(os.path.join(ROOT, "report.html"), "w", encoding="utf-8") as f:
        f.write("\n".join(out))
    print(f"Wrote report.html ({len(comparison)} products, {len(changed)} price changes)")


if __name__ == "__main__":
    main()
