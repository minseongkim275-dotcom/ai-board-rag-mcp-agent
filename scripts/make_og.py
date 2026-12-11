"""static/og.png (링크 공유 미리보기 1200x630) 를 만든다. 문구를 바꾸면 다시 실행: python scripts/make_og.py
Windows 의 맑은 고딕을 쓴다. 다른 OS 면 FONT 경로를 바꿀 것.
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 1200, 630
FONT = Path("C:/Windows/Fonts")
OUT = Path(__file__).resolve().parent.parent / "static" / "og.png"


def font(bold, size):
    return ImageFont.truetype(str(FONT / ("malgunbd.ttf" if bold else "malgun.ttf")), size)


img = Image.new("RGB", (W, H), "#f4f4f7")

# 흐린 파란 빛
glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
ImageDraw.Draw(glow).ellipse((-200, 260, 400, 860), fill=(114, 147, 243, 90))
img.paste(glow.filter(ImageFilter.GaussianBlur(90)), (0, 0), glow.filter(ImageFilter.GaussianBlur(90)))

d = ImageDraw.Draw(img)
d.ellipse((520, 250, 1260, 990), outline="#d3d4de", width=120)  # 회색 고리

# 오른쪽 위 그라데이션 호
ring = Image.new("RGBA", (W, H), (0, 0, 0, 0))
grad = Image.new("RGBA", (W, H))
for x in range(W):
    t = x / W
    ImageDraw.Draw(grad).line([(x, 0), (x, H)], fill=(int(114 - 29 * t), int(147 + 55 * t), int(243 + 1 * t), 255))
mask = Image.new("L", (W, H), 0)
ImageDraw.Draw(mask).ellipse((880, -330, 1360, 150), outline=255, width=70)
ring.paste(grad, (0, 0), mask)
img.paste(ring, (0, 0), ring)

d.text((80, 92), "FULL-STACK · SYSTEMS · AI", font=font(True, 22), fill="#7293f3")
d.text((80, 140), "C로 만든 DB부터 Flutter 앱까지, 직접 만드는 풀스택 개발자", font=font(False, 30), fill="#444444")
d.text((76, 230), "구현하며 이해하고,", font=font(True, 82), fill="#222222")
d.text((76, 340), "숫자로 증명하다", font=font(True, 82), fill="#222222")
d.text((80, 500), "김민성", font=font(True, 40), fill="#222222")
d.text((210, 512), "Mini-DBMS · Mini-Redis · Mini-React · Pintos · 찍밥", font=font(False, 24), fill="#666666")

img.save(OUT, optimize=True)
print(OUT, OUT.stat().st_size // 1024, "KB")
