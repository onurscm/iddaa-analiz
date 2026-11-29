"""bilyoner.com'un iddaa sayfasının hangi veri uç noktalarını kullandığını keşfeder.

Gerçek bir tarayıcıyla futbol bülten sayfası açılır, sayfanın kendi yaptığı JSON
istekleri kaydedilir. Çıktı probe/ klasörüne yazılır: istek listesi, büyük JSON
yanıtlarının örnekleri, ekran görüntüsü. Bu bilgilerle kalıcı veri çekici yazılır.
"""
from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path("probe")
PAGES = [
    "https://www.bilyoner.com/iddaa/futbol",
    "https://www.bilyoner.com/iddaa",
]
MAX_BODY = 4_000_000


def direct_check() -> dict:
    res = {}
    for u in ("https://www.bilyoner.com/", "https://www.bilyoner.com/iddaa/futbol"):
        try:
            req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=20) as r:
                res[u] = {"status": r.status, "len": len(r.read())}
        except Exception as e:  # noqa: BLE001
            res[u] = {"error": str(e)}
    return res


def main() -> int:
    OUT.mkdir(exist_ok=True)
    log = {"direct": direct_check(), "requests": []}
    saved = 0
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(locale="tr-TR", timezone_id="Europe/Istanbul",
                            viewport={"width": 1280, "height": 900},
                            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36")
        page = ctx.new_page()

        def on_response(resp):
            nonlocal saved
            ct = resp.headers.get("content-type", "")
            entry = {"url": resp.url, "status": resp.status, "type": ct, "method": resp.request.method}
            if "json" in ct:
                try:
                    body = resp.body()
                    entry["bytes"] = len(body)
                    if 1000 < len(body) < MAX_BODY and saved < 40 and 'tjk' not in resp.url and 'parameters' not in resp.url:
                        saved += 1
                        fn = OUT / f"resp_{saved:02d}.json"
                        fn.write_bytes(body)
                        entry["saved"] = fn.name
                        if resp.request.post_data:
                            entry["post"] = resp.request.post_data[:2000]
                        entry["req_headers"] = {k: v for k, v in resp.request.headers.items()
                                                if k.lower() not in ("cookie", "authorization")}
                except Exception as e:  # noqa: BLE001
                    entry["err"] = str(e)
            log["requests"].append(entry)

        page.on("response", on_response)
        # 2. aşama: bir maçın detayını aç (tüm seçenekler)
        try:
            page.goto(PAGES[0], wait_until="networkidle", timeout=60000)
            page.wait_for_timeout(3000)
            hrefs = page.eval_on_selector_all("a[href]", "els => els.map(e => e.getAttribute('href'))")
            (OUT / "links.json").write_text(json.dumps(sorted(set(h for h in hrefs if h)), ensure_ascii=False, indent=1))
            cand = [h for h in hrefs if h and "/iddaa/" in h and any(ch.isdigit() for ch in h)]
            log["detail_candidates"] = cand[:20]
            before = len(log["requests"])
            if cand:
                page.goto("https://www.bilyoner.com" + cand[0] if cand[0].startswith("/") else cand[0], wait_until="networkidle", timeout=60000)
            else:
                # bağlantı yoksa ilk maç satırına tıkla
                page.locator("text=/\\+\\d{2,}/").first.click(timeout=10000)
            page.wait_for_timeout(5000)
            page.screenshot(path=str(OUT / "detail.png"))
            log["detail_url"] = page.url
            log["detail_requests"] = [r["url"] for r in log["requests"][before:] if "json" in r.get("type", "")]
        except Exception as e:  # noqa: BLE001
            log["detail_error"] = str(e)
        PAGES_ = PAGES[:0]
        for i, u in enumerate(PAGES_):
            try:
                page.goto(u, wait_until="networkidle", timeout=60000)
            except Exception as e:  # noqa: BLE001
                log.setdefault("nav_errors", []).append({"url": u, "error": str(e)})
            page.wait_for_timeout(4000)
            page.mouse.wheel(0, 4000)
            page.wait_for_timeout(3000)
            page.screenshot(path=str(OUT / f"page_{i}.png"))
            (OUT / f"page_{i}.title.txt").write_text(page.title() + "\n" + page.url)
        b.close()
    (OUT / "requests.json").write_text(json.dumps(log, ensure_ascii=False, indent=1))
    print(f"{len(log['requests'])} istek, {saved} JSON kaydedildi")
    print(json.dumps(log["direct"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
