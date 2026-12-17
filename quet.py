#!/usr/bin/env python3
"""Quét từ khóa trong tu-khoa/*.txt, tìm ảnh miễn phí bản quyền, lưu vào anh/<tinh>/<canh>/.
Định dạng tu-khoa/<ten>.txt (xem tu-khoa/mau.txt):
  # tinh: phu-tho
  # moi-canh: 3
  t1-c1 | Đền Hùng; Phú Thọ | Hung Kings Temple; Phu Tho
Ảnh người dùng tải lên: bỏ vào thư mục cảnh với tên bất kỳ (không bắt đầu bằng 2 chữ số và dấu gạch, ví dụ user-1.jpg) -> được ưu tiên, cảnh đó dừng tìm.
"""
import os, sys, io, json, glob, re, time, subprocess
from PIL import Image
import tim_anh as T

ROOT = os.path.dirname(os.path.abspath(__file__))
ANH = os.path.join(ROOT, "anh")
TOI_DA_UNSPLASH = 35   # gói Demo: 50 lượt/giờ
MAX_THU = 4            # thử tối đa 4 lần mà không thêm được ảnh nào thì tạm bỏ (sửa từ khóa sẽ thử lại)
MAX_LAN_QUET_CANH = 12 # tối đa số cảnh xử lý mỗi lần quét
MIN_CANH_DAI = 1000

def doc_tu_khoa():
    out = []
    for p in sorted(glob.glob(os.path.join(ROOT, "tu-khoa", "*.txt"))):
        if os.path.basename(p).startswith("mau"): continue
        tinh, moi = None, 3
        for ln in open(p, encoding="utf-8"):
            ln = ln.strip()
            if not ln: continue
            m = re.match(r"#\s*tinh\s*:\s*(\S+)", ln, re.I)
            if m: tinh = m.group(1); continue
            m = re.match(r"#\s*moi-canh\s*:\s*(\d+)", ln, re.I)
            if m: moi = int(m.group(1)); continue
            if ln.startswith("#"): continue
            parts = [x.strip() for x in ln.split("|")]
            if len(parts) < 3 or not tinh: continue
            canh = parts[0].lower()
            vi = [x.strip() for x in parts[1].split(";") if x.strip()]
            en = [x.strip() for x in parts[2].split(";") if x.strip()]
            out.append(dict(tinh=tinh, canh=canh, vi=vi, en=en, moi=moi, nguon_file=os.path.basename(p)))
    return out

def LA_BOT(f): return bool(re.match(r"^\d\d-", f))

def sig(c): return "|".join(c["vi"] + c["en"])

def main():
    K = T.keys()
    print("Độ dài khóa:", {n: len(v) for n, v in K.items()}, "(Unsplash ~43 ký tự, Pixabay ~34 ký tự)")
    print("Nguồn có khóa:", [n for n in ("PIXABAY_KEY", "UNSPLASH_KEY", "PEXELS_KEY") if n in K], "+ Openverse")
    st_path = os.path.join(ROOT, "trang-thai.json")
    state = json.load(open(st_path)) if os.path.exists(st_path) else {}
    unsplash_dung, xu_ly, them = 0, 0, 0
    for c in doc_tu_khoa():
        d = os.path.join(ANH, c["tinh"], c["canh"]); os.makedirs(d, exist_ok=True)
        key = f"{c['tinh']}/{c['canh']}"
        s = state.setdefault(key, {"thu": 0})
        if s.get("sig") != sig(c): s.update(sig=sig(c), thu=0)   # từ khóa đổi -> thử lại
        meta_p = os.path.join(d, "nguon.json")
        meta = json.load(open(meta_p)) if os.path.exists(meta_p) else {}
        files = [f for f in os.listdir(d) if f.lower().endswith(".jpg")]
        if any(not LA_BOT(f) for f in files): continue
        if len(files) >= c["moi"] or s["thu"] >= MAX_THU: continue
        if xu_ly >= MAX_LAN_QUET_CANH: break
        xu_ly += 1
        queries = c["en"] + c["vi"]
        K2 = dict(K)
        if unsplash_dung >= TOI_DA_UNSPLASH: K2.pop("UNSPLASH_KEY", None)
        else: unsplash_dung += len(queries) if "UNSPLASH_KEY" in K2 else 0
        _, cands, errs = T.search_scene(key, queries[:4], K2, 6)
        for e in errs: print("  lỗi", key, e[:150], file=sys.stderr)
        daco = {(m["src"], m["id"]) for m in meta.values()}
        added = 0
        for cd in cands:
            if len(files) + added >= c["moi"]: break
            if (cd["src"], cd["id"]) in daco: continue
            if cd["w"] and max(cd["w"], cd["h"]) < MIN_CANH_DAI: continue
            if not cd.get("license"): continue
            try:
                data = T.get(cd["full"], timeout=90)
                im = Image.open(io.BytesIO(data)).convert("RGB")
                if max(im.size) < MIN_CANH_DAI: continue
                if max(im.size) > 2000: im.thumbnail((2000, 2000))
                name = f"{len(files) + added + 1:02d}-{cd['src'].split('/')[0]}-{re.sub(r'[^A-Za-z0-9]', '', cd['id'])[:12]}.jpg"
                im.save(os.path.join(d, name), quality=85, optimize=True)
                if cd.get("dl_ping") and "UNSPLASH_KEY" in K:
                    try: T.get(cd["dl_ping"], {"Authorization": "Client-ID " + K["UNSPLASH_KEY"]})
                    except Exception: pass
                meta[name] = {x: cd.get(x, "") for x in ("src", "id", "author", "page", "license", "license_url")}
                meta[name]["rong"], meta[name]["cao"] = im.size
                added += 1
            except Exception as e:
                print("  bỏ qua ảnh", cd.get("src"), cd.get("id"), str(e)[:100], file=sys.stderr)
        s["thu"] = 0 if added else s["thu"] + 1
        them += added
        json.dump(meta, open(meta_p, "w"), ensure_ascii=False, indent=1)
        print(f"{key}: +{added} (tổng {len(files) + added}/{c['moi']}) thử={s['thu']}", flush=True)
    json.dump(state, open(st_path, "w"), ensure_ascii=False, indent=1)
    tao_tien_do()
    print("Đã thêm", them, "ảnh")

def tao_tien_do():
    out = []
    for c in doc_tu_khoa():
        d = os.path.join(ANH, c["tinh"], c["canh"])
        files = sorted(f for f in os.listdir(d) if f.lower().endswith(".jpg")) if os.path.isdir(d) else []
        meta_p = os.path.join(d, "nguon.json"); meta = json.load(open(meta_p)) if os.path.exists(meta_p) else {}
        user = [f for f in files if not LA_BOT(f)]
        tt = "Đã có (ảnh bạn gửi)" if user else ("Đã đủ" if len(files) >= c["moi"] else ("Thiếu ảnh" if files else "Chưa có ảnh"))
        out.append(dict(tinh=c["tinh"], canh=c["canh"], vi=c["vi"], en=c["en"], can=c["moi"], so_anh=len(files), trang_thai=tt,
                        anh=[dict(file=f"anh/{c['tinh']}/{c['canh']}/{f}", **meta.get(f, {"src": "user", "license": "Ảnh người dùng gửi"})) for f in files]))
    json.dump(dict(cap_nhat=time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()), canh=out), open(os.path.join(ROOT, "tien-do.json"), "w"), ensure_ascii=False, indent=1)

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "tien-do": tao_tien_do()
    else: main()
