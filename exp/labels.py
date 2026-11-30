"""瀹為獙鐢細鐢熸垚浜哄伐鏍囨敞鐢ㄧ殑鏍锋湰琛紙24 涓偣锛屾瘡鏉＄墖瀛愮瓑璺濆彇鏍凤級銆?
鐢熸垚 exp/labels/points.json + exp/labels/sheet.jpg锛堝甫搴忓彿涓庢椂闂寸爜锛夈€?浜哄伐鏍囨敞鍐欒繘 labels.json锛欴=姝ｅ湪绀鸿寖鐨勬憜濮夸富浣擄紝P=鐓х墖/骞荤伅鐗囬噷鐨勫Э鍔匡紝T=涓绘挱鐗瑰啓/绾枃瀛椼€?"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from bench import clip_of, frame_at  # noqa: E402
from app.pipeline import media  # noqa: E402

ROOT = os.path.dirname(os.path.abspath(__file__))
LAB = os.path.join(ROOT, "labels")
RIDS = ["res_817859d40e", "res_dd92c1ea01", "res_00df447592"]
PER = 12


def main():
    os.makedirs(LAB, exist_ok=True)
    points = []
    for rid in RIDS:
        dur = media.duration(clip_of(rid))
        for i in range(PER):
            t = round((i + 0.5) * dur / PER, 2)
            points.append({"idx": len(points), "rid": rid, "t": t,
                           "frame": frame_at(rid, t)})
    with open(os.path.join(LAB, "points.json"), "w", encoding="utf-8") as fh:
        json.dump(points, fh, ensure_ascii=False, indent=1)

    # 鎷肩増锛? 鍒?脳 6 琛岋紝宸︿笂瑙掔儳搴忓彿 + 鏃堕棿
    from PIL import Image, ImageDraw
    cols, w, label_h = 4, 420, 26
    cells = []
    for p in points:
        im = Image.open(p["frame"]).convert("RGB")
        h = int(im.height * w / im.width)
        cells.append((p, im.resize((w, h), Image.LANCZOS)))
    ch = max(c[1].height for c in cells)
    rows = (len(cells) + cols - 1) // cols
    canvas = Image.new("RGB", (cols * w, rows * (ch + label_h)), (12, 12, 14))
    d = ImageDraw.Draw(canvas)
    for i, (p, im) in enumerate(cells):
        c, r = i % cols, i // cols
        x, y = c * w, r * (ch + label_h)
        canvas.paste(im, (x, y))
        tag = p["rid"].replace("res_", "")
        d.text((x + 4, y + ch + 6), f"#{i:02d} {tag} @{int(p['t'])}s", fill=(250, 220, 120))
    out = os.path.join(LAB, "sheet.jpg")
    canvas.save(out, quality=90)
    print(out, canvas.size, len(points), "points")


if __name__ == "__main__":
    main()
