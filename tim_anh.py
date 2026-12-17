#!/usr/bin/env python3
"""Tìm ảnh nhanh cho video TikTok: gọi song song Pixabay, Unsplash, Pexels, Openverse.

BƯỚC 1 - tìm và ghép ảnh lưới để chọn:
  python3 tim_anh.py tim canh.json ~/work/xx/ung-vien
  canh.json: {"vinh": ["Ha Long Bay", "halong boats"], "pho": ["pho bo"], ...}
  -> ung-vien/luoi-1.jpg, luoi-2.jpg ... (mỗi tấm 5 cảnh x 6 ảnh, có số), ung-vien/ung-vien.json
  Cảnh đã có ảnh trong thư mục --co-san (ảnh người dùng gửi) thì bỏ qua.

BƯỚC 2 - tải ảnh gốc đã chọn và ghi nguồn:
  python3 tim_anh.py tai ~/work/xx/ung-vien ~/work/xx/dl vinh=3 pho=1 ...
  -> dl/vinh.jpg, dl/pho.jpg, dl/credits.json, dl/nguon-anh.md (dán vào file mô tả)

Khóa API đọc từ biến môi trường hoặc file ~/.anh_keys.json:
  PIXABAY_KEY, UNSPLASH_KEY (Access Key), PEXELS_KEY. Thiếu khóa nào thì bỏ nguồn đó.
Wikimedia không dùng ở đây (chậm). Openverse chỉ lấy ảnh dùng thương mại được, bỏ Wikimedia.
"""
import sys, os, json, urllib.request, urllib.parse, io, argparse
from concurrent.futures import ThreadPoolExecutor

UA = {"User-Agent": "CultureShortVideo/1.0 (educational; python-urllib)"}
HERE = os.path.dirname(os.path.abspath(__file__))
FONT = os.path.join(HERE, "..", "tinh-thanh-viet-nam", "mau-anh-bia", "fonts", "BeVietnamPro-ExtraBold.ttf")

def keys():
    k = {}
    p = os.path.expanduser("~/.anh_keys.json")
    if os.path.exists(p): k.update(json.load(open(p)))
    for n, alts in {"PIXABAY_KEY": ["PIXABAY_API_KEY"], "UNSPLASH_KEY": ["UNSPLASH_ACCESS_KEY"], "PEXELS_KEY": ["PEXELS_API_KEY"]}.items():
        for e in [n] + alts:
            if os.environ.get(e): k[n] = os.environ[e]
    k = {a: b.strip().strip('"').strip("'").strip() for a, b in k.items()}
    return k

import time, threading, urllib.error
OV_LOCK = threading.Semaphore(1)  # Openverse không khóa: giới hạn tốc độ, gọi lần lượt

def get(url, headers=None, timeout=25, tries=5):
    h = dict(UA); h.update(headers or {})
    for i in range(tries):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=timeout).read()
        except urllib.error.HTTPError as e:
            if e.code != 429 or i == tries - 1: raise
            time.sleep(min(30, int(e.headers.get("retry-after") or 0) or 2 * (i + 1)))

def getj(url, headers=None, tries=5):
    return json.loads(get(url, headers, tries=tries))

# Mỗi hàm trả về list ứng viên: src, id, thumb, full, w, h, author, page, license
def s_pixabay(q, K, n):
    if "PIXABAY_KEY" not in K: return []
    r = getj("https://pixabay.com/api/?" + urllib.parse.urlencode({"key": K["PIXABAY_KEY"], "q": q[:100], "image_type": "photo", "per_page": max(3, n), "safesearch": "true"}))
    return [dict(src="pixabay", id=str(x["id"]), thumb=x["webformatURL"], full=x["largeImageURL"], w=x["imageWidth"], h=x["imageHeight"],
                 author=x["user"], page=x["pageURL"], license="Pixabay Content License") for x in r["hits"]]

def s_unsplash(q, K, n):
    if "UNSPLASH_KEY" not in K: return []
    r = getj("https://api.unsplash.com/search/photos?" + urllib.parse.urlencode({"query": q, "per_page": n}), {"Authorization": "Client-ID " + K["UNSPLASH_KEY"], "Accept-Version": "v1"})
    return [dict(src="unsplash", id=x["id"], thumb=x["urls"]["small"], full=x["urls"]["raw"] + "&w=2000&fm=jpg&q=85", w=x["width"], h=x["height"],
                 author=x["user"]["name"], page=x["links"]["html"] + "?utm_source=shape_3d_hayho&utm_medium=referral", license="Unsplash License",
                 dl_ping=x["links"]["download_location"]) for x in r["results"]
            if not x.get("premium") and "plus.unsplash" not in x["urls"]["raw"]]

def s_pexels(q, K, n):
    if "PEXELS_KEY" not in K: return []
    r = getj("https://api.pexels.com/v1/search?" + urllib.parse.urlencode({"query": q, "per_page": n}), {"Authorization": K["PEXELS_KEY"]})
    return [dict(src="pexels", id=str(x["id"]), thumb=x["src"]["medium"], full=x["src"]["large2x"], w=x["width"], h=x["height"],
                 author=x["photographer"], page=x["url"], license="Pexels License") for x in r["photos"]]

def s_openverse(q, K, n):
    with OV_LOCK:
        r = getj("https://api.openverse.org/v1/images/?" + urllib.parse.urlencode({"q": q, "page_size": n, "license_type": "commercial,modification", "excluded_source": "wikimedia", "mature": "false"}), tries=2)
    out = []
    for x in r["results"]:
        lic = ("CC " + x["license"].upper() + " " + (x.get("license_version") or "")).strip() if x["license"] not in ("cc0", "pdm") else x["license"].upper()
        out.append(dict(src="openverse/" + (x.get("source") or ""), id=x["id"], thumb=x["url"] if "staticflickr" in x["url"] else (x.get("thumbnail") or x["url"]), full=x["url"], w=x.get("width") or 0, h=x.get("height") or 0,
                        author=x.get("creator") or "", page=x.get("foreign_landing_url") or "", license=lic, license_url=x.get("license_url", "")))
    return out

SOURCES = [s_pixabay, s_unsplash, s_pexels, s_openverse]

def search_scene(key, queries, K, per):
    """Gọi mọi nguồn x mọi từ khóa song song, xen kẽ kết quả các nguồn, bỏ trùng."""
    jobs = [(f, q) for q in queries for f in SOURCES]
    res, errs = {}, []
    def run(j):
        f, q = j
        try: return j, f(q, K, per)
        except Exception as e: errs.append(f"{f.__name__[2:]}:{q}: {e}"); return j, []
    with ThreadPoolExecutor(len(jobs)) as ex:
        for j, r in ex.map(run, jobs): res[j] = r
    lists = [res[j] for j in jobs]
    seen, out = set(), []
    for i in range(max((len(l) for l in lists), default=0)):
        for l in lists:
            if i < len(l) and (l[i]["src"], l[i]["id"]) not in seen:
                seen.add((l[i]["src"], l[i]["id"])); out.append(l[i])
    # ưu tiên ảnh đủ lớn (cạnh ngắn >= 1000px) và ảnh dọc
    out.sort(key=lambda c: (min(c["w"], c["h"]) < 1000 if c["w"] else False, -(c["h"] / c["w"]) if c["w"] else 0))
    return key, out, errs

def cmd_tim(a):
    from PIL import Image, ImageDraw, ImageFont
    K = keys(); print("Nguồn có khóa:", [n for n in ("PIXABAY_KEY", "UNSPLASH_KEY", "PEXELS_KEY") if n in K], "+ Openverse", flush=True)
    plan = json.load(open(a.canh)); os.makedirs(a.out, exist_ok=True)
    have = set()
    if a.co_san and os.path.isdir(a.co_san):
        have = {os.path.splitext(f)[0] for f in os.listdir(a.co_san)}
    todo = {k: (v if isinstance(v, list) else [v]) for k, v in plan.items() if k not in have}
    if have & set(plan): print("Bỏ qua (đã có ảnh):", sorted(have & set(plan)))
    cand = {}
    with ThreadPoolExecutor(4) as ex:
        for k, c, errs in ex.map(lambda kv: search_scene(kv[0], kv[1], K, a.moi_nguon), todo.items()):
            cand[k] = c[:a.so]
            for e in errs: print("  lỗi", k, e[:160], file=sys.stderr)
            print(f"{k}: {len(c)} kết quả", flush=True)
    # tải ảnh nhỏ song song
    T = 220
    def thumb(c):
        try:
            im = Image.open(io.BytesIO(get(c["thumb"]))).convert("RGB"); im.thumbnail((T * 2, T * 2))
            w, h = im.size; s = min(w, h); return im.crop(((w - s) // 2, (h - s) // 2, (w - s) // 2 + s, (h - s) // 2 + s)).resize((T, T))
        except Exception: return None
    flat = [c for k in cand for c in cand[k]]
    with ThreadPoolExecutor(24) as ex: ims = list(ex.map(thumb, flat))
    tm = {id(c): im for c, im in zip(flat, ims)}
    try: f = ImageFont.truetype(FONT, 22); fs = ImageFont.truetype(FONT, 15)
    except Exception: f = fs = ImageFont.load_default()
    keys_ = list(cand); LW = 170; per_sheet = a.canh_moi_tam
    for si in range(0, len(keys_), per_sheet):
        ks = keys_[si:si + per_sheet]
        ncol = max(1, max(len(cand[k]) for k in ks))
        sheet = Image.new("RGB", (LW + ncol * (T + 6), len(ks) * (T + 6)), (25, 25, 25)); d = ImageDraw.Draw(sheet)
        for r, k in enumerate(ks):
            y = r * (T + 6); d.text((8, y + T // 2 - 14), k, font=f, fill=(255, 220, 80))
            for i, c in enumerate(cand[k]):
                x = LW + i * (T + 6); im = tm[id(c)]
                if im: sheet.paste(im, (x, y))
                d.rectangle((x, y, x + 34, y + 26), fill=(0, 0, 0)); d.text((x + 8, y + 1), str(i + 1), font=f, fill=(255, 255, 255))
                info = f"{c['src'].split('/')[-1][:9]} {c['w']}x{c['h']}"
                d.rectangle((x, y + T - 20, x + T, y + T), fill=(0, 0, 0)); d.text((x + 4, y + T - 19), info, font=fs, fill=(200, 200, 200))
        p = os.path.join(a.out, f"luoi-{si // per_sheet + 1}.jpg"); sheet.save(p, quality=80); print("Ảnh lưới:", p)
    json.dump(cand, open(os.path.join(a.out, "ung-vien.json"), "w"), ensure_ascii=False, indent=1)

def cmd_tai(a):
    K = keys(); cand = json.load(open(os.path.join(a.ung_vien, "ung-vien.json"))); os.makedirs(a.out, exist_ok=True)
    cp = os.path.join(a.out, "credits.json"); cred = json.load(open(cp)) if os.path.exists(cp) else {}
    picks = []
    for s in a.chon:
        k, i = s.split("="); picks.append((k, cand[k][int(i) - 1]))
    def dl(kc):
        k, c = kc
        try:
            data = get(c["full"], timeout=90)
            if c.get("dl_ping") and "UNSPLASH_KEY" in K:  # yêu cầu của Unsplash API khi tải ảnh
                try: get(c["dl_ping"], {"Authorization": "Client-ID " + K["UNSPLASH_KEY"]})
                except Exception: pass
            from PIL import Image
            im = Image.open(io.BytesIO(data)).convert("RGB")
            if max(im.size) > 2400: im.thumbnail((2400, 2400))
            im.save(os.path.join(a.out, k + ".jpg"), quality=92)
            return k, c, f"ok {im.size[0]}x{im.size[1]}"
        except Exception as e: return k, c, f"LỖI {e}"
    with ThreadPoolExecutor(10) as ex:
        for k, c, st in ex.map(dl, picks):
            print(k, st, flush=True)
            if st.startswith("ok"):
                cred[k] = {x: c.get(x, "") for x in ("src", "id", "author", "page", "license", "license_url")}
    json.dump(cred, open(cp, "w"), ensure_ascii=False, indent=1)
    with open(os.path.join(a.out, "nguon-anh.md"), "w") as fo:
        for k, c in cred.items():
            fo.write(f"- {k}: ảnh của {c['author'] or 'không rõ'}, {c['src'].split('/')[-1].capitalize()}, {c['license']} ({c['page']})\n")
    print("Nguồn ảnh:", os.path.join(a.out, "nguon-anh.md"))

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest="cmd", required=True)
    t = sp.add_parser("tim"); t.add_argument("canh"); t.add_argument("out")
    t.add_argument("--so", type=int, default=6, help="số ứng viên mỗi cảnh"); t.add_argument("--moi-nguon", type=int, default=4)
    t.add_argument("--canh-moi-tam", type=int, default=5); t.add_argument("--co-san", help="thư mục ảnh người dùng gửi (tên file = tên cảnh)")
    d = sp.add_parser("tai"); d.add_argument("ung_vien"); d.add_argument("out"); d.add_argument("chon", nargs="+")
    a = ap.parse_args(); {"tim": cmd_tim, "tai": cmd_tai}[a.cmd](a)
