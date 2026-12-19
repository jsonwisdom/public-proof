#!/usr/bin/env python3
"""Deterministic Black Bar Press social-card builder. Python stdlib only.
Builds PNG + Open Graph HTML. Never deploys or posts to X.
"""
import html
import json
import re
import struct
import zlib
from pathlib import Path
from urllib.parse import quote

BASE = "https://press.jsonwisdom.com"
WIDTH, HEIGHT = 1200, 630
# Original 5x7 block glyphs. Each pair is a five-bit row encoded in hex.
RAW = {
"A":"0e 11 11 1f 11 11 11","B":"1e 11 11 1e 11 11 1e",
"C":"0f 10 10 10 10 10 0f","D":"1e 11 11 11 11 11 1e",
"E":"1f 10 10 1e 10 10 1f","F":"1f 10 10 1e 10 10 10",
"G":"0f 10 10 17 11 11 0f","H":"11 11 11 1f 11 11 11",
"I":"1f 04 04 04 04 04 1f","J":"07 02 02 02 12 12 0c",
"K":"11 12 14 18 14 12 11","L":"10 10 10 10 10 10 1f",
"M":"11 1b 15 15 11 11 11","N":"11 19 15 13 11 11 11",
"O":"0e 11 11 11 11 11 0e","P":"1e 11 11 1e 10 10 10",
"Q":"0e 11 11 11 15 12 0d","R":"1e 11 11 1e 14 12 11",
"S":"0f 10 10 0e 01 01 1e","T":"1f 04 04 04 04 04 04",
"U":"11 11 11 11 11 11 0e","V":"11 11 11 11 11 0a 04",
"W":"11 11 11 15 15 1b 11","X":"11 11 0a 04 0a 11 11",
"Y":"11 11 0a 04 04 04 04","Z":"1f 01 02 04 08 10 1f",
"0":"0e 11 13 15 19 11 0e","1":"04 0c 04 04 04 04 0e",
"2":"0e 11 01 02 04 08 1f","3":"1e 01 01 0e 01 01 1e",
"4":"02 06 0a 12 1f 02 02","5":"1f 10 10 1e 01 01 1e",
"6":"0e 10 10 1e 11 11 0e","7":"1f 01 02 04 08 08 08",
"8":"0e 11 11 0e 11 11 0e","9":"0e 11 11 0f 01 01 0e",
" ":"00 00 00 00 00 00 00","-":"00 00 00 1f 00 00 00",
".":"00 00 00 00 00 0c 0c","!":"04 04 04 04 04 00 04",
"|":"04 04 04 04 04 04 04",":":"00 04 04 00 04 04 00",
"&":"0c 12 14 08 15 12 0d"
}
FONT = {k: [int(r, 16) for r in v.split()] for k, v in RAW.items()}

def chunk(label, data):
    return (struct.pack(">I", len(data)) + label + data
            + struct.pack(">I", zlib.crc32(label + data) & 0xffffffff))

def card_png(title, kicker):
    pixels = bytearray(WIDTH * HEIGHT * 3)
    for y in range(HEIGHT):
        shade = 7 + y // 51
        for x in range(WIDTH):
            offset = (y * WIDTH + x) * 3
            pixels[offset:offset+3] = bytes((shade, shade + 9, shade + 20))
    def rect(x0, y0, x1, y1, rgb):
        for y in range(max(0, y0), min(HEIGHT, y1)):
            left, right = max(0, x0), min(WIDTH, x1)
            if left < right:
                start = (y * WIDTH + left) * 3
                pixels[start:start + (right-left)*3] = bytes(rgb) * (right-left)
    def line(x0, y0, x1, y1, rgb, size=4):
        steps = max(abs(x1-x0), abs(y1-y0), 1)
        for step in range(steps+1):
            x = round(x0 + (x1-x0)*step/steps)
            y = round(y0 + (y1-y0)*step/steps)
            rect(x-size//2, y-size//2, x+(size+1)//2, y+(size+1)//2, rgb)
    def text(value, x, y, scale, rgb):
        for letter in value.upper():
            if letter not in FONT:
                raise ValueError("Unsupported art character: " + letter)
            for row, bits in enumerate(FONT[letter]):
                for col in range(5):
                    if bits & (1 << (4-col)):
                        rect(x+col*scale, y+row*scale,
                             x+(col+1)*scale, y+(row+1)*scale, rgb)
            x += 6*scale

    cyan, gold = (63,224,238), (255,202,105)
    white, muted = (242,247,252), (155,181,197)
    rect(0, 0, 17, HEIGHT, cyan)
    rect(17, 0, 23, HEIGHT, gold)
    rect(62, 50, 1139, 54, gold)
    rect(62, 563, 1139, 567, gold)
    text("BLACK BAR PRESS", 65, 85, 5, cyan)
    text("LADY WAR | BOX D", 65, 137, 4, gold)
    lines = title.upper().split("\n")
    if len(lines) > 3 or any(len(line) > 17 for line in lines):
        raise ValueError("Cover title must have <=3 lines, <=17 characters each")
    for index, value in enumerate(lines):
        text(value, 64, 218 + index*86, 10, white)
    text(kicker.upper()[:31], 65, 520, 4, muted)
    # Original crown and shield geometry. No external images or font files.
    cx = 990
    for y in range(195, 390):
        span = int(105 * (1-abs(y-290)/170))
        rect(cx-span, y, cx+span, y+1, (26,64,79))
    points = [(916,235),(927,180),(965,218),(990,168),
              (1017,218),(1057,180),(1067,235),(916,235)]
    for start, end in zip(points, points[1:]):
        line(*start, *end, gold, 7)
    rect(921,246,1063,258,gold)
    for y in range(272,330):
        span = int((y-272)*.75)
        rect(cx-span,y,cx+span,y+1,(46,101,118))
    line(922,287,990,359,cyan,6)
    line(990,359,1059,287,cyan,6)
    scanlines = b"".join(b"\x00" + pixels[y*WIDTH*3:(y+1)*WIDTH*3]
                         for y in range(HEIGHT))
    return (b"\x89PNG\r\n\x1a\n" +
            chunk(b"IHDR", struct.pack(">IIBBBBB",WIDTH,HEIGHT,8,2,0,0,0)) +
            chunk(b"IDAT",zlib.compress(scanlines,9)) +
            chunk(b"IEND",b""))

def page_html(c):
    slug=c["slug"]
    url=f"{BASE}/campaigns/{slug}/"
    image=url+"card.png"
    description=c["description"]
    tweet=c["tweet"].replace("{url}",url)
    if len(tweet)>280:raise ValueError("X tweet exceeds 280 Unicode code points")
    properties={"og:type":"article","og:title":c["title"],"og:description":description,
        "og:url":url,"og:image":image,"og:image:secure_url":image,
        "og:image:type":"image/png","og:image:width":"1200","og:image:height":"630"}
    meta="\n".join('<meta property="'+k+'" content="'+html.escape(v,quote=True)+'">'
                  for k,v in properties.items())
    meta+='\n<meta name="twitter:card" content="summary_large_image">'
    meta+="\n"+"\n".join('<meta name="twitter:'+k+'" content="'+html.escape(v,quote=True)+'">'
                  for k,v in [("title",c["title"]),("description",description),("image",image)])
    body="".join("<p>"+html.escape(t)+"</p>" for t in c["paragraphs"])
    referral=c.get("referral_url")
    if referral:
        if not re.fullmatch(r"https://coinbase\.com/join/[A-Za-z0-9]+\?src=ios-link",referral):
            raise ValueError("Unexpected referral URL")
        body+='<p><a rel="nofollow sponsored noopener noreferrer" href="'+html.escape(referral,quote=True)+'">Personal Coinbase referral</a> — I may receive referral rewards. Eligibility and terms apply. Crypto involves risk.</p>'
    share="https://twitter.com/intent/tweet?text="+quote(tweet,safe="")
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>'+html.escape(c["title"])+' | Black Bar Press</title>'
        '<meta name="description" content="'+html.escape(description,quote=True)+'">'
        +meta+'<style>body{background:#0b1420;color:#f2f6fa;font:19px/1.65 system-ui;margin:0}'
        'main{max-width:850px;margin:auto;padding:22px}h1{font-size:clamp(32px,6vw,64px);line-height:1.1}'
        'img{width:100%;height:auto;border:1px solid #e9b96a}a{color:#66e6f0}'
        '.button{display:inline-block;background:#f9c771;color:#10151d;padding:13px 20px;'
        'border-radius:8px;font-weight:bold;margin-top:10px}.note{color:#bac5cf;font-size:14px}'
        '</style></head><body><main><p>BLACK BAR PRESS / COMPUTERWISDOM</p>'
        '<h1>'+html.escape(c["title"])+'</h1><img src="card.png" width="1200" height="630"'
        ' alt="Lady War Box D cover: '+html.escape(c["title"],quote=True)+'">'
        +body+'<p class="note">Independent commentary. Not affiliated with or endorsed by Coinbase.'
        ' Verify all protection and pricing claims against current official program terms.</p>'
        '<a class="button" href="'+html.escape(share,quote=True)+'">Compose on X — Jason approves before posting</a>'
        '<p class="note">X controls whether the link image preview displays. This does not attach native X media.</p>'
        '<p><a href="/">Black Bar Press home</a></p></main></body></html>')

def build_campaigns(root, output):
    data=json.loads((root/"site/blackbarpress/campaigns.json").read_text(encoding="utf-8"))
    if not isinstance(data,list) or not data:raise ValueError("No campaigns found")
    seen=set()
    for item in data:
        slug=item["slug"]
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*",slug) or slug in seen:
            raise ValueError("Invalid or repeated campaign slug")
        seen.add(slug)
        dest=output/"campaigns"/slug
        dest.mkdir(parents=True,exist_ok=True)
        image=card_png(item["cover_title"],item["cover_kicker"])
        if len(image)>5_000_000:raise ValueError("Social image too large")
        (dest/"card.png").write_bytes(image)
        (dest/"index.html").write_text(page_html(item),encoding="utf-8")
        if f"{BASE}/campaigns/{slug}/card.png" not in (dest/"index.html").read_text():
            raise ValueError("Missing absolute preview image URL")
        print("BBP_SOCIAL_PASS",slug,len(image),"PNG bytes; publication HOLD")

def selftest():
    a=card_png("PROTECT\nTHE HUMAN","THREE DAUGHTERS")
    assert a[:8]==b"\x89PNG\r\n\x1a\n"
    assert struct.unpack(">II",a[16:24])==(1200,630)
    assert a==card_png("PROTECT\nTHE HUMAN","THREE DAUGHTERS")
    print("BBP_SOCIAL_SELFTEST_PASS deterministic 1200x630 PNG")
