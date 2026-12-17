#!/usr/bin/env python3
"""Xuất ảnh đã chọn để dựng video: python3 xuat.py <tinh> <thu-muc-ra> [tiền tố cảnh, ví dụ t1]
Mỗi cảnh -> <thu-muc-ra>/<canh>.jpg (ưu tiên ảnh user-, sau đó ảnh đầu tiên) + credits.json + nguon-anh.md"""
import sys, os, json, shutil, re
tinh, out = sys.argv[1], sys.argv[2]; pre = sys.argv[3] if len(sys.argv) > 3 else ""
root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "anh", tinh); os.makedirs(out, exist_ok=True); cred = {}
for canh in sorted(os.listdir(root)):
    if not canh.startswith(pre): continue
    d = os.path.join(root, canh); fs = sorted(f for f in os.listdir(d) if f.endswith(".jpg"))
    if not fs: print("THIẾU:", canh); continue
    f = next((x for x in fs if not re.match(r"^\d\d-", x)), fs[0]); shutil.copy(os.path.join(d, f), os.path.join(out, canh + ".jpg"))
    mp = os.path.join(d, "nguon.json"); m = json.load(open(mp)).get(f, {}) if os.path.exists(mp) else {}
    cred[canh] = dict(m) if m else {"src": "user", "author": "người dùng gửi", "license": "ảnh người dùng gửi", "page": ""}
json.dump(cred, open(os.path.join(out, "credits.json"), "w"), ensure_ascii=False, indent=1)
with open(os.path.join(out, "nguon-anh.md"), "w") as fo:
    for k, c in cred.items(): fo.write(f"- {k}: ảnh của {c.get('author') or 'không rõ'}, {c['src'].split('/')[-1].capitalize()}, {c['license']} ({c.get('page','')})\n")
print("Đã xuất", len(cred), "cảnh vào", out)
