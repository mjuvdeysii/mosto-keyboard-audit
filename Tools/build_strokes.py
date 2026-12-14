#!/usr/bin/env python3
"""Build offline handwriting stroke template database -> Keyboard/Resources/strokes.bin (magic 'MSTK').

Offline build tool ONLY (never imported by Engine/ or Keyboard/).
Sources:
  - AnimCJK graphicsZhHans.txt (Arphic Public License ONLY; primary PRC simplified stroke medians)
  - Make Me a Hanzi graphics.txt (Arphic Public License ONLY; supplemental stroke medians)
  - Tools/data/tghz_2013_8105.tsv (State Council 8,105 standard Hanzi tiers & tone-marked pinyin)
  - mozillazg/pinyin-data pinyin.txt (MIT License; tone-marked pinyin for extended/traditional Hanzi)
  - Tools/data/unihan_pingfang_ext.tsv & Keyboard/Resources/lexicon.bin (offline syllable fallback & priors)
  - Programmatically generated multi-style templates for digits 0-9, Latin A-Za-z, and CJK/ASCII punctuation.

Binary format: MSTK v1 (little-endian, 4-byte aligned, read-only zero-copy mmap)
  Header (64 bytes):
    0..4   magic           "MSTK"
    4..8   version         uint32 = 1
    8..12  pointsPerStroke uint32 = 8
    12..16 maxStrokeBucket uint32 = 32
    16..20 templateCount   uint32
    20..24 totalStrokes    uint32
    24..28 stringPoolBytes uint32
    28..32 flags           uint32 = 0
    32..36 bucketTableOff  uint32  (33 * 8 bytes: [startIdx: u32, count: u32] for buckets 0..32)
    36..40 templateTableOff uint32 (templateCount * 20 bytes)
    40..44 strokePointsOff uint32  (totalStrokes * 16 bytes: 8 * (x: u8, y: u8))
    44..48 strokeMetaOff   uint32  (totalStrokes * 4 bytes: dirAngle, arcLen, turn, straightness)
    48..52 stringPoolOff   uint32  (UTF-8 text & tone-marked pinyin bytes)
    52..64 reserved        12 zero bytes

  TemplateEntry (20 bytes):
    0..4   strokeStart     uint32
    4..8   textOff         uint32
    8..12  readingOff      uint32
    12..14 freqPrior       uint16  (0..1640)
    14     strokeCount     uint8   (actual stroke count, 1..40)
    15     textLen         uint8
    16     readingLen      uint8
    17     category        uint8   (1=TGHZ-L1, 2=TGHZ-L2, 3=TGHZ-L3, 4=CJK-Ext, 5=Digit, 6=Latin, 7=Punct)
    18     aspectByte      uint8   (round(255 * w / (w + h)))
    19     flags           uint8   (bit 0: isVariant)
"""

import argparse
import json
import math
import os
import struct
import sys
import unicodedata
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
POINTS_PER_STROKE = 8
MAX_STROKE_BUCKET = 32
NORM_SPAN = 250.0
NORM_CENTER = 127.5

URLS = {
    "animcjk_graphicsZhHans.txt": "https://raw.githubusercontent.com/parsimonhi/animCJK/master/graphicsZhHans.txt",
    "mmah_graphics.txt": "https://raw.githubusercontent.com/skishore/makemeahanzi/master/graphics.txt",
    "mozillazg_pinyin.txt": "https://raw.githubusercontent.com/mozillazg/pinyin-data/master/pinyin.txt",
}

CAT_TGHZ_L1 = 1
CAT_TGHZ_L2 = 2
CAT_TGHZ_L3 = 3
CAT_CJK_EXT = 4
CAT_DIGIT = 5
CAT_LATIN = 6
CAT_PUNCT = 7


def ensure_cached(cache_dir: str, filename: str) -> str:
    os.makedirs(cache_dir, exist_ok=True)
    path = os.path.join(cache_dir, filename)
    if os.path.exists(path) and os.path.getsize(path) > 1024:
        return path
    url = URLS[filename]
    print(f"Downloading {url} -> {path} ...", file=sys.stderr)
    req = urllib.request.Request(url, headers={"User-Agent": "MostoStrokeBuilder/1.0"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = resp.read()
    with open(path, "wb") as f:
        f.write(data)
    return path


def strip_tones(py: str) -> str:
    nfd = unicodedata.normalize("NFD", py.lower())
    out = "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")
    return out.replace("ü", "v")


def load_tghz(path: str):
    """Returns dict: char -> (index, level, [tone_pinyins])."""
    out = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.startswith("#") or not line.strip():
                continue
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 5:
                continue
            idx = int(parts[0])
            ch = parts[1]
            level = int(parts[3])
            pinyins = [p.strip() for p in parts[4].split(",") if p.strip()]
            out[ch] = (idx, level, pinyins)
    return out


def load_lexicon_priors(path: str):
    """Extract calibrated single-char frequency scores & primary syllable from lexicon.bin."""
    scores = {}
    best_syl = {}
    if not os.path.exists(path):
        return scores, best_syl
    with open(path, "rb") as f:
        data = f.read()
    if len(data) < 24 or data[:4] != b"XHLX":
        return scores, best_syl
    _ver, syl_count, entry_count, syl_blob_count, _text_len = struct.unpack_from("<5I", data, 4)
    o = 24
    syls = []
    for _ in range(syl_count):
        syls.append(data[o : o + 8].split(b"\x00", 1)[0].decode("utf-8"))
        o += 8
    entries_off = o + syl_count * 8
    syl_blob_off = entries_off + entry_count * 12
    text_off = syl_blob_off + syl_blob_count * 2
    for i in range(entry_count):
        eo = entries_off + i * 12
        t_off, s_off, score, t_len, s_cnt = struct.unpack_from("<IIhBB", data, eo)
        if s_cnt == 1 and 1 <= t_len <= 4:
            txt = data[text_off + t_off : text_off + t_off + t_len].decode("utf-8", errors="ignore")
            if len(txt) == 1:
                if txt not in scores or score > scores[txt]:
                    scores[txt] = max(0, int(score))
                    sid = struct.unpack_from("<H", data, syl_blob_off + s_off * 2)[0]
                    best_syl[txt] = syls[sid]
    return scores, best_syl


def load_mozillazg_pinyins(path: str):
    """Parse MIT-licensed mozillazg/pinyin-data pinyin.txt (format: 'U+4E00: yī  # 一')."""
    out = {}
    if not os.path.exists(path):
        return out
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or not line.startswith("U+"):
                continue
            code_part, _, rest = line.partition(":")
            if not rest:
                continue
            py_part = rest.split("#", 1)[0].strip()
            if not py_part:
                continue
            try:
                cp = int(code_part[2:].strip(), 16)
                ch = chr(cp)
            except (ValueError, OverflowError):
                continue
            pys = [p.strip() for p in py_part.split(",") if p.strip()]
            if pys:
                out[ch] = pys
    return out


def load_unihan_ext_syllables(path: str):
    """Offline fallback toneless syllables from Tools/data/unihan_pingfang_ext.tsv."""
    out = {}
    if not os.path.exists(path):
        return out
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.startswith("#") or not line.strip():
                continue
            parts = line.rstrip("\n").split("\t")
            if len(parts) >= 3 and len(parts[0]) == 1:
                syls = [p.strip() for p in parts[2].split(",") if p.strip()]
                if syls:
                    out[parts[0]] = syls[0]
    return out


def load_graphics(path: str):
    """Returns dict: char -> list of strokes, already converted to screen coords (y down)."""
    out = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            obj = json.loads(line)
            ch = obj.get("character")
            meds = obj.get("medians")
            if not ch or not meds or len(ch) != 1:
                continue
            strokes = []
            for s in meds:
                if not s:
                    continue
                # Both AnimCJK graphicsZhHans.txt & Make Me a Hanzi graphics.txt have Y-up (0,900 top-left).
                pts = [(float(pt[0]), 900.0 - float(pt[1])) for pt in s]
                strokes.append(pts)
            if strokes:
                out[ch] = strokes
    return out


# MARK: - Normalization, Resampling, and Feature Extraction (must mirror HandwritingRecognizer.swift exactly!)


def resample_stroke(pts, k=POINTS_PER_STROKE):
    """Equidistant arc-length resampling to exactly k points."""
    cleaned = [pts[0]]
    for p in pts[1:]:
        dx = p[0] - cleaned[-1][0]
        dy = p[1] - cleaned[-1][1]
        if dx * dx + dy * dy > 1e-8:
            cleaned.append(p)
    if len(cleaned) == 1:
        return [cleaned[0]] * k

    cum = [0.0]
    for i in range(1, len(cleaned)):
        dx = cleaned[i][0] - cleaned[i - 1][0]
        dy = cleaned[i][1] - cleaned[i - 1][1]
        cum.append(cum[-1] + math.hypot(dx, dy))
    total = cum[-1]
    if total < 1e-5:
        return [cleaned[0]] * k

    res = []
    seg = 0
    for idx in range(k):
        target = total * idx / (k - 1)
        while seg + 1 < len(cum) - 1 and cum[seg + 1] < target:
            seg += 1
        seg_len = cum[seg + 1] - cum[seg]
        if seg_len < 1e-7:
            res.append(cleaned[seg])
        else:
            t = max(0.0, min(1.0, (target - cum[seg]) / seg_len))
            x = cleaned[seg][0] + t * (cleaned[seg + 1][0] - cleaned[seg][0])
            y = cleaned[seg][1] + t * (cleaned[seg + 1][1] - cleaned[seg][1])
            res.append((x, y))
    return res


def normalize_and_encode(strokes):
    """Aspect-ratio-preserving normalization into [0..255], resampling, and 4-byte stroke meta extraction."""
    xs = [p[0] for s in strokes for p in s]
    ys = [p[1] for s in strokes for p in s]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    w = max_x - min_x
    h = max_y - min_y
    cx = 0.5 * (min_x + max_x)
    cy = 0.5 * (min_y + max_y)
    span = max(w, h)

    if span < 1e-4:
        aspect_byte = 128
        norm_strokes = [[(NORM_CENTER, NORM_CENTER) for _ in s] for s in strokes]
    else:
        aspect_byte = max(0, min(255, int(round(255.0 * w / (w + h + 1e-5)))))
        scale = NORM_SPAN / span
        norm_strokes = [
            [((p[0] - cx) * scale + NORM_CENTER, (p[1] - cy) * scale + NORM_CENTER) for p in s]
            for s in strokes
        ]

    encoded_pts = []
    encoded_meta = []
    for s in norm_strokes:
        rp = resample_stroke(s, POINTS_PER_STROKE)
        # Quantized 8 points
        q_pts = []
        for x, y in rp:
            qx = max(0, min(255, int(round(x))))
            qy = max(0, min(255, int(round(y))))
            q_pts.append((qx, qy))
        encoded_pts.append(q_pts)

        # Compute 4-byte meta from resampled float coordinates
        dx_c = rp[-1][0] - rp[0][0]
        dy_c = rp[-1][1] - rp[0][1]
        chord = math.hypot(dx_c, dy_c)

        segs = []
        arc = 0.0
        for i in range(POINTS_PER_STROKE - 1):
            sdx = rp[i + 1][0] - rp[i][0]
            sdy = rp[i + 1][1] - rp[i][1]
            slen = math.hypot(sdx, sdy)
            arc += slen
            segs.append((sdx, sdy, slen))

        if chord > 2.0:
            ang = math.atan2(dy_c, dx_c)
            dir_byte = int(round((ang + math.pi) / (2.0 * math.pi) * 256.0)) & 0xFF
        else:
            # Closed loop or dot: use initial chord p0 -> p2 if non-trivial
            dx0 = rp[2][0] - rp[0][0]
            dy0 = rp[2][1] - rp[0][1]
            if math.hypot(dx0, dy0) > 2.0:
                ang = math.atan2(dy0, dx0)
                dir_byte = int(round((ang + math.pi) / (2.0 * math.pi) * 256.0)) & 0xFF
            else:
                dir_byte = 0

        arc_byte = max(0, min(255, int(round(arc * 0.5))))

        total_turn = 0.0
        for i in range(len(segs) - 1):
            dx1, dy1, l1 = segs[i]
            dx2, dy2, l2 = segs[i + 1]
            if l1 > 1.5 and l2 > 1.5:
                cross = dx1 * dy2 - dy1 * dx2
                dot = dx1 * dx2 + dy1 * dy2
                total_turn += math.atan2(cross, dot)
        turn_byte = max(0, min(255, int(round(128.0 + total_turn * (32.0 / math.pi)))))

        if arc >= 2.0:
            straight_byte = max(0, min(255, int(round(255.0 * min(1.0, chord / arc)))))
        else:
            straight_byte = 128

        encoded_meta.append((dir_byte, arc_byte, turn_byte, straight_byte))

    return aspect_byte, encoded_pts, encoded_meta


# MARK: - Parametric Curves & Programmatic Multi-Style Non-CJK Templates


def cubic_bezier(p0, p1, p2, p3, n=16):
    pts = []
    for i in range(n + 1):
        t = i / n
        mt = 1.0 - t
        x = mt**3 * p0[0] + 3 * mt**2 * t * p1[0] + 3 * mt * t**2 * p2[0] + t**3 * p3[0]
        y = mt**3 * p0[1] + 3 * mt**2 * t * p1[1] + 3 * mt * t**2 * p2[1] + t**3 * p3[1]
        pts.append((x, y))
    return pts


def quad_bezier(p0, p1, p2, n=12):
    pts = []
    for i in range(n + 1):
        t = i / n
        mt = 1.0 - t
        x = mt**2 * p0[0] + 2 * mt * t * p1[0] + t**2 * p2[0]
        y = mt**2 * p0[1] + 2 * mt * t * p1[1] + t**2 * p2[1]
        pts.append((x, y))
    return pts


def arc_pts(cx, cy, rx, ry, deg_start, deg_end, n=24):
    """Screen-space ellipse arc (0 deg = right, 90 deg = down, -90 deg = top)."""
    pts = []
    for i in range(n + 1):
        deg = deg_start + (deg_end - deg_start) * (i / n)
        rad = math.radians(deg)
        pts.append((cx + rx * math.cos(rad), cy + ry * math.sin(rad)))
    return pts


def join_parts(*parts):
    out = []
    for p in parts:
        if not out:
            out.extend(p)
        else:
            if abs(out[-1][0] - p[0][0]) < 1e-4 and abs(out[-1][1] - p[0][1]) < 1e-4:
                out.extend(p[1:])
            else:
                out.extend(p)
    return out


def build_non_cjk_templates():
    """Generate high-quality, aspect-accurate, multi-style templates for 0-9, A-Za-z, and CJK/ASCII punctuation.
    Returns list of tuples: (text, reading, freqPrior, category, isVariant, strokes)
    All coordinates are in screen space [0..1000] (y increases downwards).
    """
    tpls = []

    def add(text, strokes, category, prior, variant=False, reading=""):
        tpls.append((text, reading, prior, category, 1 if variant else 0, strokes))

    # ==================== DIGITS 0-9 ====================
    # Prior ~ 1150-1280 (competitive with common L1 Hanzi without drowning out '一' at 1640)
    # 0: taller oval (w=520, h=820) + slightly rounder hand-drawn oval, both CCW and CW
    add("0", [arc_pts(500, 500, 260, 410, -90, -450, 28)], CAT_DIGIT, 1240, variant=False)
    add("0", [arc_pts(500, 500, 260, 410, -90, 270, 28)], CAT_DIGIT, 1240, variant=True)
    add("0", [arc_pts(500, 500, 325, 395, -90, -450, 28)], CAT_DIGIT, 1240, variant=True)
    add("0", [arc_pts(500, 500, 325, 395, -90, 270, 28)], CAT_DIGIT, 1240, variant=True)

    # 1: pure vertical, serif-top vertical, full serif 1
    add("1", [[(500, 100), (500, 900)]], CAT_DIGIT, 1260, variant=False)
    add("1", [[(360, 240), (520, 100), (520, 900)]], CAT_DIGIT, 1260, variant=True)
    add("1", [[(360, 240), (520, 100), (520, 900)], [(320, 900), (720, 900)]], CAT_DIGIT, 1240, variant=True)

    # 2: smooth top arch + diag + horizontal base; and looped-bottom 2
    add(
        "2",
        [join_parts(arc_pts(500, 300, 230, 200, -165, 25, 16), [(710, 385), (250, 880), (790, 880)])],
        CAT_DIGIT,
        1250,
        variant=False,
    )
    add(
        "2",
        [
            join_parts(
                arc_pts(500, 280, 220, 180, -160, 30, 14),
                cubic_bezier((690, 370), (520, 620), (240, 800), (260, 870), 12),
                cubic_bezier((260, 870), (320, 920), (580, 840), (800, 890), 10),
            )
        ],
        CAT_DIGIT,
        1250,
        variant=True,
    )

    # 3: double right-facing arcs, and flat-top 3
    add(
        "3",
        [join_parts(arc_pts(470, 300, 230, 195, -145, 90, 16), arc_pts(480, 690, 250, 205, -90, 155, 16))],
        CAT_DIGIT,
        1250,
        variant=False,
    )
    add(
        "3",
        [join_parts([(280, 130), (720, 130), (460, 470)], arc_pts(480, 680, 250, 210, -85, 155, 16))],
        CAT_DIGIT,
        1250,
        variant=True,
    )

    # 4: 2-stroke closed triangle, 2-stroke open-top L+vert, 1-stroke continuous
    add("4", [[(600, 110), (220, 640), (810, 640)], [(620, 110), (620, 910)]], CAT_DIGIT, 1250, variant=False)
    add("4", [[(320, 140), (260, 620), (800, 620)], [(630, 140), (630, 900)]], CAT_DIGIT, 1250, variant=True)
    add("4", [[(580, 110), (220, 640), (800, 640)], [(610, 420), (610, 910)]], CAT_DIGIT, 1250, variant=True)
    add("4", [[(310, 140), (260, 600), (780, 600), (630, 320), (630, 900)]], CAT_DIGIT, 1220, variant=True)

    # 5: 2-stroke (down-belly then top bar), 1-stroke (right->left->down->belly), 1-stroke (top-left down-belly + bar)
    add(
        "5",
        [
            join_parts([(310, 140), (290, 470)], arc_pts(490, 665, 250, 225, -125, 155, 18)),
            [(310, 140), (750, 140)],
        ],
        CAT_DIGIT,
        1250,
        variant=False,
    )
    add(
        "5",
        [join_parts([(750, 140), (310, 140), (290, 470)], arc_pts(490, 665, 250, 225, -125, 155, 18))],
        CAT_DIGIT,
        1250,
        variant=True,
    )

    # 6: top-right curving down-left into CCW bottom loop
    add(
        "6",
        [
            join_parts(
                cubic_bezier((670, 120), (420, 160), (240, 420), (260, 690), 16),
                arc_pts(500, 690, 240, 210, 180, -195, 20),
            )
        ],
        CAT_DIGIT,
        1250,
        variant=False,
    )
    add(
        "6",
        [
            join_parts(
                cubic_bezier((600, 100), (340, 260), (250, 500), (270, 700), 14),
                arc_pts(500, 690, 230, 200, 175, -185, 20),
            )
        ],
        CAT_DIGIT,
        1250,
        variant=True,
    )

    # 7: 1-stroke classic, 2-stroke with crossbar
    add("7", [[(250, 140), (760, 140), (410, 900)]], CAT_DIGIT, 1250, variant=False)
    add("7", [[(250, 140), (760, 140), (410, 900)], [(380, 520), (710, 520)]], CAT_DIGIT, 1240, variant=True)
    add("7", [[(250, 240), (250, 140), (760, 140), (410, 900)]], CAT_DIGIT, 1240, variant=True)

    # 8: S-figure starting top-right CCW-top -> CW-bottom, mirror top-left, and 2-circle stacked
    add(
        "8",
        [
            join_parts(
                arc_pts(500, 305, 205, 190, -50, -255, 14),
                arc_pts(500, 690, 245, 205, -105, 255, 16),
                arc_pts(500, 305, 205, 190, 75, -50, 10),
            )
        ],
        CAT_DIGIT,
        1250,
        variant=False,
    )
    add(
        "8",
        [
            join_parts(
                arc_pts(500, 305, 205, 190, -130, 75, 14),
                arc_pts(500, 690, 245, 205, -75, -435, 16),
                arc_pts(500, 305, 205, 190, 105, 230, 10),
            )
        ],
        CAT_DIGIT,
        1250,
        variant=True,
    )
    add(
        "8",
        [arc_pts(500, 305, 205, 190, -90, -450, 18), arc_pts(500, 695, 240, 205, -90, -450, 18)],
        CAT_DIGIT,
        1230,
        variant=True,
    )

    # 9: 1-stroke CCW circle + straight stem, 1-stroke curved stem, 2-stroke
    add(
        "9",
        [join_parts(arc_pts(490, 320, 225, 200, -15, -375, 20), [(715, 300), (650, 900)])],
        CAT_DIGIT,
        1250,
        variant=False,
    )
    add(
        "9",
        [
            join_parts(
                arc_pts(490, 320, 225, 200, -15, -375, 20),
                cubic_bezier((715, 300), (700, 650), (580, 860), (330, 890), 14),
            )
        ],
        CAT_DIGIT,
        1250,
        variant=True,
    )
    add("9", [arc_pts(490, 320, 225, 200, -90, -450, 20), [(715, 240), (660, 900)]], CAT_DIGIT, 1230, variant=True)

    # ==================== UPPERCASE A-Z ====================
    LP = 1180
    # A
    add("A", [[(500, 110), (200, 890)], [(500, 110), (800, 890)], [(310, 620), (690, 620)]], CAT_LATIN, LP, False)
    add("A", [[(200, 890), (500, 110), (800, 890)], [(310, 620), (690, 620)]], CAT_LATIN, LP, True)
    # B
    add(
        "B",
        [
            [(260, 120), (260, 880)],
            join_parts(
                [(260, 120), (530, 120)],
                arc_pts(530, 305, 195, 185, -90, 90, 14),
                [(530, 490), (260, 490), (550, 490)],
                arc_pts(550, 685, 215, 195, -90, 90, 14),
                [(550, 880), (260, 880)],
            ),
        ],
        CAT_LATIN,
        LP,
        False,
    )
    add(
        "B",
        [
            [(260, 120), (260, 880)],
            join_parts([(260, 120), (530, 120)], arc_pts(530, 305, 195, 185, -90, 90, 12), [(530, 490), (260, 490)]),
            join_parts([(260, 490), (550, 490)], arc_pts(550, 685, 215, 195, -90, 90, 12), [(550, 880), (260, 880)]),
        ],
        CAT_LATIN,
        LP,
        True,
    )
    # C
    add("C", [arc_pts(540, 500, 290, 380, -40, -320, 24)], CAT_LATIN, LP, False)
    # D
    add(
        "D",
        [
            [(260, 120), (260, 880)],
            join_parts([(260, 120), (470, 120)], arc_pts(470, 500, 310, 380, -90, 90, 20), [(470, 880), (260, 880)]),
        ],
        CAT_LATIN,
        LP,
        False,
    )
    add(
        "D",
        [
            join_parts(
                [(260, 120), (260, 880), (470, 880)],
                arc_pts(470, 500, 310, 380, 90, -90, 20),
                [(470, 120), (260, 120)],
            )
        ],
        CAT_LATIN,
        LP,
        True,
    )
    # E
    add(
        "E",
        [[(270, 120), (270, 880)], [(270, 120), (760, 120)], [(270, 495), (690, 495)], [(270, 880), (760, 880)]],
        CAT_LATIN,
        LP,
        False,
    )
    add(
        "E",
        [[(270, 120), (270, 880), (760, 880)], [(270, 120), (760, 120)], [(270, 495), (690, 495)]],
        CAT_LATIN,
        LP,
        True,
    )
    add("E", [[(760, 120), (270, 120), (270, 880), (760, 880)], [(270, 495), (690, 495)]], CAT_LATIN, LP, True)
    # F
    add("F", [[(280, 120), (280, 880)], [(280, 120), (760, 120)], [(280, 495), (680, 495)]], CAT_LATIN, LP, False)
    add("F", [[(760, 120), (280, 120), (280, 880)], [(280, 495), (680, 495)]], CAT_LATIN, LP, True)
    # G
    add(
        "G",
        [join_parts(arc_pts(520, 500, 300, 380, -40, -360, 24), [(820, 500), (540, 500)])],
        CAT_LATIN,
        LP,
        False,
    )
    add(
        "G",
        [join_parts(arc_pts(520, 500, 300, 380, -40, -360, 24), [(820, 500), (820, 860)]), [(540, 520), (830, 520)]],
        CAT_LATIN,
        LP,
        True,
    )
    # H
    add("H", [[(250, 120), (250, 880)], [(750, 120), (750, 880)], [(250, 495), (750, 495)]], CAT_LATIN, LP, False)
    # I
    add("I", [[(500, 120), (500, 880)]], CAT_LATIN, 1170, False)
    add("I", [[(320, 120), (680, 120)], [(500, 120), (500, 880)], [(320, 880), (680, 880)]], CAT_LATIN, LP, True)
    # J
    add("J", [join_parts([(650, 120), (650, 680)], arc_pts(460, 680, 190, 200, 0, 165, 14))], CAT_LATIN, LP, False)
    add(
        "J",
        [[(380, 120), (760, 120)], join_parts([(630, 120), (630, 680)], arc_pts(440, 680, 190, 200, 0, 165, 14))],
        CAT_LATIN,
        LP,
        True,
    )
    # K
    add("K", [[(260, 120), (260, 880)], [(750, 120), (260, 520)], [(420, 400), (770, 880)]], CAT_LATIN, LP, False)
    add("K", [[(260, 120), (260, 880)], [(750, 120), (260, 520), (770, 880)]], CAT_LATIN, LP, True)
    # L
    add("L", [[(280, 120), (280, 880), (760, 880)]], CAT_LATIN, LP, False)
    # M
    add("M", [[(190, 880), (190, 120), (500, 600), (810, 120), (810, 880)]], CAT_LATIN, LP, False)
    add("M", [[(190, 120), (190, 880)], [(190, 120), (500, 600), (810, 120), (810, 880)]], CAT_LATIN, LP, True)
    add(
        "M",
        [[(190, 120), (190, 880)], [(190, 120), (500, 600)], [(500, 600), (810, 120)], [(810, 120), (810, 880)]],
        CAT_LATIN,
        LP,
        True,
    )
    # N
    add("N", [[(240, 880), (240, 120), (760, 880), (760, 120)]], CAT_LATIN, LP, False)
    add("N", [[(240, 120), (240, 880)], [(240, 120), (760, 880), (760, 120)]], CAT_LATIN, LP, True)
    add("N", [[(240, 120), (240, 880)], [(240, 120), (760, 880)], [(760, 120), (760, 880)]], CAT_LATIN, LP, True)
    # O (rounder than digit 0)
    add("O", [arc_pts(500, 500, 355, 390, -90, -450, 28)], CAT_LATIN, LP, False)
    add("O", [arc_pts(500, 500, 355, 390, -90, 270, 28)], CAT_LATIN, LP, True)
    # P
    add(
        "P",
        [
            [(270, 120), (270, 880)],
            join_parts([(270, 120), (540, 120)], arc_pts(540, 320, 210, 200, -90, 90, 16), [(540, 520), (270, 520)]),
        ],
        CAT_LATIN,
        LP,
        False,
    )
    add(
        "P",
        [
            join_parts(
                [(270, 880), (270, 120), (540, 120)],
                arc_pts(540, 320, 210, 200, -90, 90, 16),
                [(540, 520), (270, 520)],
            )
        ],
        CAT_LATIN,
        LP,
        True,
    )
    # Q
    add("Q", [arc_pts(490, 480, 330, 360, -90, -450, 28), [(580, 640), (850, 910)]], CAT_LATIN, LP, False)
    # R
    add(
        "R",
        [
            [(260, 120), (260, 880)],
            join_parts(
                [(260, 120), (530, 120)],
                arc_pts(530, 310, 205, 190, -90, 90, 16),
                [(530, 500), (260, 500)],
                [(480, 500), (770, 880)],
            ),
        ],
        CAT_LATIN,
        LP,
        False,
    )
    add(
        "R",
        [
            [(260, 120), (260, 880)],
            join_parts([(260, 120), (530, 120)], arc_pts(530, 310, 205, 190, -90, 90, 16), [(530, 500), (260, 500)]),
            [(480, 500), (770, 880)],
        ],
        CAT_LATIN,
        LP,
        True,
    )
    # S
    add(
        "S",
        [join_parts(arc_pts(500, 305, 225, 190, -30, -270, 16), arc_pts(500, 690, 240, 200, -90, 160, 16))],
        CAT_LATIN,
        LP,
        False,
    )
    # T
    add("T", [[(200, 130), (800, 130)], [(500, 130), (500, 880)]], CAT_LATIN, LP, False)
    # U
    add("U", [join_parts([(250, 120), (250, 640)], arc_pts(500, 640, 250, 240, 180, 0, 18), [(750, 640), (750, 120)])], CAT_LATIN, LP, False)
    # V
    add("V", [[(210, 130), (500, 880), (790, 130)]], CAT_LATIN, LP, False)
    # W
    add("W", [[(140, 140), (310, 880), (500, 360), (690, 880), (860, 140)]], CAT_LATIN, LP, False)
    add("W", [[(140, 140), (320, 880), (520, 320)], [(480, 320), (680, 880), (860, 140)]], CAT_LATIN, LP, True)
    # X
    add("X", [[(230, 130), (770, 870)], [(770, 130), (230, 870)]], CAT_LATIN, LP, False)
    # Y
    add("Y", [[(220, 130), (500, 510), (780, 130)], [(500, 510), (500, 880)]], CAT_LATIN, LP, False)
    add("Y", [[(220, 130), (500, 510)], [(780, 130), (500, 510), (500, 880)]], CAT_LATIN, LP, True)
    # Z
    add("Z", [[(230, 140), (770, 140), (230, 860), (770, 860)]], CAT_LATIN, LP, False)
    add("Z", [[(230, 140), (770, 140), (230, 860), (770, 860)], [(370, 500), (630, 500)]], CAT_LATIN, LP, True)

    # ==================== LOWERCASE a-z ====================
    lp = 1190
    # a: single-story 1-stroke (CCW circle + right down-hook) & 2-stroke
    add(
        "a",
        [join_parts(arc_pts(460, 540, 220, 230, -30, -380, 20), [(680, 340), (680, 760), (760, 790)])],
        CAT_LATIN,
        lp,
        False,
    )
    add("a", [arc_pts(460, 540, 220, 230, -30, -380, 20), [(680, 320), (680, 780)]], CAT_LATIN, lp, True)
    # b: 1-stroke & 2-stroke
    add("b", [join_parts([(270, 120), (270, 860)], arc_pts(485, 650, 215, 210, 150, -165, 20))], CAT_LATIN, lp, False)
    add("b", [[(270, 120), (270, 860)], arc_pts(485, 650, 215, 210, -145, 165, 20)], CAT_LATIN, lp, True)
    # c
    add("c", [arc_pts(530, 540, 230, 240, -38, -322, 22)], CAT_LATIN, lp - 15, False)
    # d: 1-stroke (CCW circle + tall right stem) & 2-stroke
    add(
        "d",
        [join_parts(arc_pts(470, 650, 220, 210, -25, -375, 20), [(690, 520), (690, 120), (690, 860)])],
        CAT_LATIN,
        lp,
        False,
    )
    add("d", [arc_pts(470, 650, 220, 210, -25, -375, 20), [(690, 120), (690, 860)]], CAT_LATIN, lp, True)
    # e: middle horizontal -> CCW loop
    add(
        "e",
        [join_parts([(280, 530), (730, 530)], arc_pts(500, 540, 230, 240, 0, -325, 22))],
        CAT_LATIN,
        lp,
        False,
    )
    # f
    add(
        "f",
        [join_parts(arc_pts(610, 260, 130, 140, -30, -180, 12), [(480, 260), (480, 880)]), [(310, 440), (680, 440)]],
        CAT_LATIN,
        lp,
        False,
    )
    # g: CCW circle + descender hook
    add(
        "g",
        [
            join_parts(
                arc_pts(480, 420, 210, 200, -20, -380, 18),
                [(690, 280), (690, 740)],
                arc_pts(490, 740, 200, 150, 0, 155, 12),
            )
        ],
        CAT_LATIN,
        lp,
        False,
    )
    add(
        "g",
        [
            arc_pts(480, 420, 210, 200, -90, -450, 18),
            join_parts([(690, 240), (690, 740)], arc_pts(490, 740, 200, 150, 0, 155, 12)),
        ],
        CAT_LATIN,
        lp,
        True,
    )
    # h
    add(
        "h",
        [join_parts([(270, 120), (270, 860), (270, 560)], arc_pts(490, 560, 220, 180, 180, 0, 14), [(710, 560), (710, 860)])],
        CAT_LATIN,
        lp,
        False,
    )
    add(
        "h",
        [[(270, 120), (270, 860)], join_parts(arc_pts(490, 560, 220, 180, 180, 0, 14), [(710, 560), (710, 860)])],
        CAT_LATIN,
        lp,
        True,
    )
    # i
    add("i", [[(500, 360), (500, 860)], [(495, 175), (505, 205)]], CAT_LATIN, lp, False)
    # j
    add(
        "j",
        [join_parts([(560, 340), (560, 750)], arc_pts(420, 750, 140, 140, 0, 160, 12)), [(555, 160), (565, 190)]],
        CAT_LATIN,
        lp,
        False,
    )
    # k
    add("k", [[(280, 120), (280, 860)], [(680, 410), (280, 650), (710, 860)]], CAT_LATIN, lp, False)
    add("k", [[(280, 120), (280, 860)], [(680, 410), (280, 650)], [(430, 560), (710, 860)]], CAT_LATIN, lp, True)
    # l
    add("l", [[(500, 110), (500, 890)]], CAT_LATIN, 1185, False)
    add("l", [[(470, 120), (470, 830), (540, 880), (610, 850)]], CAT_LATIN, lp, True)
    # m
    add(
        "m",
        [
            join_parts(
                [(180, 360), (180, 820), (180, 520)],
                arc_pts(340, 520, 160, 150, 180, 0, 12),
                [(500, 520), (500, 820), (500, 520)],
                arc_pts(660, 520, 160, 150, 180, 0, 12),
                [(820, 520), (820, 820)],
            )
        ],
        CAT_LATIN,
        lp,
        False,
    )
    add(
        "m",
        [
            [(180, 360), (180, 820)],
            join_parts(
                arc_pts(340, 520, 160, 150, 180, 0, 12),
                [(500, 520), (500, 820), (500, 520)],
                arc_pts(660, 520, 160, 150, 180, 0, 12),
                [(820, 520), (820, 820)],
            ),
        ],
        CAT_LATIN,
        lp,
        True,
    )
    # n
    add(
        "n",
        [join_parts([(260, 350), (260, 840), (260, 520)], arc_pts(490, 520, 230, 175, 180, 0, 14), [(720, 520), (720, 840)])],
        CAT_LATIN,
        lp,
        False,
    )
    add(
        "n",
        [[(260, 350), (260, 840)], join_parts(arc_pts(490, 520, 230, 175, 180, 0, 14), [(720, 520), (720, 840)])],
        CAT_LATIN,
        lp,
        True,
    )
    # o
    add("o", [arc_pts(500, 540, 250, 250, -90, -450, 26)], CAT_LATIN, lp - 20, False)
    add("o", [arc_pts(500, 540, 250, 250, -90, 270, 26)], CAT_LATIN, lp - 20, True)
    # p
    add("p", [join_parts([(280, 250), (280, 910), (280, 440)], arc_pts(490, 460, 210, 200, -150, 165, 20))], CAT_LATIN, lp, False)
    add("p", [[(280, 250), (280, 910)], arc_pts(490, 460, 210, 200, -150, 165, 20)], CAT_LATIN, lp, True)
    # q
    add(
        "q",
        [join_parts(arc_pts(470, 440, 215, 200, -25, -375, 20), [(685, 280), (685, 910)])],
        CAT_LATIN,
        lp,
        False,
    )
    add("q", [arc_pts(470, 440, 215, 200, -90, -450, 20), [(685, 260), (685, 910)]], CAT_LATIN, lp, True)
    # r
    add("r", [join_parts([(320, 350), (320, 840), (320, 510)], arc_pts(520, 510, 200, 160, 180, -45, 12))], CAT_LATIN, lp, False)
    add("r", [[(320, 350), (320, 840)], arc_pts(520, 510, 200, 160, 180, -40, 12)], CAT_LATIN, lp, True)
    # s
    add(
        "s",
        [join_parts(arc_pts(500, 415, 180, 145, -28, -270, 14), arc_pts(500, 700, 195, 155, -90, 155, 14))],
        CAT_LATIN,
        lp - 15,
        False,
    )
    # t
    add(
        "t",
        [join_parts([(480, 150), (480, 740)], arc_pts(610, 740, 130, 130, 180, 45, 10)), [(300, 380), (690, 380)]],
        CAT_LATIN,
        lp,
        False,
    )
    # u
    add(
        "u",
        [join_parts([(260, 350), (260, 670)], arc_pts(480, 670, 220, 175, 180, 0, 14), [(700, 670), (700, 350), (700, 840)])],
        CAT_LATIN,
        lp,
        False,
    )
    add(
        "u",
        [join_parts([(260, 350), (260, 670)], arc_pts(480, 670, 220, 175, 180, 0, 14), [(700, 670), (700, 350)]), [(700, 350), (700, 840)]],
        CAT_LATIN,
        lp,
        True,
    )
    # v
    add("v", [[(260, 350), (500, 840), (740, 350)]], CAT_LATIN, lp - 15, False)
    # w
    add("w", [[(160, 360), (320, 840), (500, 460), (680, 840), (840, 360)]], CAT_LATIN, lp - 15, False)
    # x
    add("x", [[(270, 350), (730, 830)], [(730, 350), (270, 830)]], CAT_LATIN, lp - 15, False)
    # y
    add("y", [[(260, 330), (500, 690)], [(740, 330), (350, 910)]], CAT_LATIN, lp, False)
    add(
        "y",
        [
            join_parts(
                [(270, 320), (270, 560)],
                arc_pts(485, 560, 215, 160, 180, 0, 12),
                [(700, 560), (700, 320), (700, 780)],
                arc_pts(510, 780, 190, 130, 0, 150, 12),
            )
        ],
        CAT_LATIN,
        lp,
        True,
    )
    # z
    add("z", [[(260, 350), (740, 350), (260, 830), (740, 830)]], CAT_LATIN, lp - 15, False)

    # ==================== CHINESE & ENGLISH PUNCTUATION ====================
    PP = 1120
    # ，(Chinese comma: short curve top-right down-left)
    add("，", [quad_bezier((540, 300), (560, 560), (360, 780), 12)], CAT_PUNCT, PP, False)
    add(",", [quad_bezier((540, 300), (560, 560), (360, 780), 12)], CAT_PUNCT, PP - 80, False)
    # 。(Chinese hollow circle period: exact circle, CCW & CW)
    add("。", [arc_pts(500, 500, 340, 340, -90, -450, 26)], CAT_PUNCT, PP + 20, False)
    add("。", [arc_pts(500, 500, 340, 340, -90, 270, 26)], CAT_PUNCT, PP + 20, True)
    # . (single tap dot)
    add(".", [[(500, 500), (500, 500)]], CAT_PUNCT, PP - 50, False)
    # ？ & ?
    q_stroke0 = join_parts(arc_pts(490, 300, 220, 185, -165, 55, 16), [(610, 455), (500, 565), (500, 680)])
    q_dot = [(495, 830), (505, 865)]
    add("？", [q_stroke0, q_dot], CAT_PUNCT, PP + 40, False)
    add("?", [q_stroke0, q_dot], CAT_PUNCT, PP - 60, False)
    # ！ & !
    add("！", [[(500, 120), (500, 660)], [(495, 830), (505, 865)]], CAT_PUNCT, PP + 40, False)
    add("!", [[(500, 120), (500, 660)], [(495, 830), (505, 865)]], CAT_PUNCT, PP - 60, False)
    # 、(Chinese dunhao: diagonal top-left to bottom-right)
    add("、", [[(320, 280), (680, 720)]], CAT_PUNCT, PP + 10, False)
    add("、", [quad_bezier((320, 300), (520, 480), (670, 720), 10)], CAT_PUNCT, PP + 10, True)
    # ； & ;
    add("；", [[(495, 210), (505, 250)], quad_bezier((510, 540), (520, 710), (370, 860), 12)], CAT_PUNCT, PP, False)
    add(";", [[(495, 210), (505, 250)], quad_bezier((510, 540), (520, 710), (370, 860), 12)], CAT_PUNCT, PP - 80, False)
    # ： & :
    add("：", [[(495, 240), (505, 275)], [(495, 725), (505, 760)]], CAT_PUNCT, PP + 10, False)
    add(":", [[(495, 240), (505, 275)], [(495, 725), (505, 760)]], CAT_PUNCT, PP - 80, False)
    # （ & (
    add("（", [quad_bezier((630, 110), (320, 500), (630, 890), 18)], CAT_PUNCT, PP + 20, False)
    add("(", [quad_bezier((630, 110), (320, 500), (630, 890), 18)], CAT_PUNCT, PP - 70, False)
    # ） & )
    add("）", [quad_bezier((370, 110), (680, 500), (370, 890), 18)], CAT_PUNCT, PP + 20, False)
    add(")", [quad_bezier((370, 110), (680, 500), (370, 890), 18)], CAT_PUNCT, PP - 70, False)
    # 「 (left corner bracket: down-up? No, right-to-left-then-down OR up-then-right)
    add("「", [[(760, 160), (260, 160), (260, 840)]], CAT_PUNCT, PP, False)
    add("「", [[(260, 840), (260, 160), (760, 160)]], CAT_PUNCT, PP, True)
    # 」 (right corner bracket: top-down-then-left)
    add("」", [[(740, 160), (740, 840), (240, 840)]], CAT_PUNCT, PP, False)
    add("」", [[(240, 840), (740, 840), (740, 160)]], CAT_PUNCT, PP, True)
    # — (em-dash) & - (hyphen)
    add("—", [[(100, 500), (900, 500)]], CAT_PUNCT, PP - 40, False)
    add("-", [[(180, 500), (820, 500)]], CAT_PUNCT, PP - 100, False)
    # … (ellipsis: 3 horizontal dots)
    add("…", [[(160, 495), (175, 505)], [(495, 495), (510, 505)], [(825, 495), (840, 505)]], CAT_PUNCT, PP + 20, False)

    return tpls


def choose_primary_reading(ch, tghz_info, dict_pinyins, lex_syl):
    """Pick the best tone-marked Mandarin reading for a Hanzi character."""
    candidates = []
    if tghz_info:
        candidates.extend(tghz_info[2])
    if ch in dict_pinyins:
        for p in dict_pinyins[ch]:
            if p not in candidates:
                candidates.append(p)
    if not candidates:
        return lex_syl or ""
    if lex_syl:
        for p in candidates:
            if strip_tones(p) == lex_syl:
                return p
    return candidates[0]


def main():
    parser = argparse.ArgumentParser(description="Build Mosto offline handwriting strokes.bin")
    parser.add_argument("--cache-dir", default="/tmp/hw_data", help="Directory for cached open-source stroke datasets")
    parser.add_argument(
        "--output",
        default=os.path.join(ROOT, "Keyboard", "Resources", "strokes.bin"),
        help="Output binary path",
    )
    args = parser.parse_args()

    tghz_path = os.path.join(ROOT, "Tools", "data", "tghz_2013_8105.tsv")
    unihan_ext_path = os.path.join(ROOT, "Tools", "data", "unihan_pingfang_ext.tsv")
    lex_path = os.path.join(ROOT, "Keyboard", "Resources", "lexicon.bin")

    anim_g = ensure_cached(args.cache_dir, "animcjk_graphicsZhHans.txt")
    mmah_g = ensure_cached(args.cache_dir, "mmah_graphics.txt")
    mz_py = ensure_cached(args.cache_dir, "mozillazg_pinyin.txt")

    tghz = load_tghz(tghz_path)
    lex_scores, lex_syls = load_lexicon_priors(lex_path)
    unihan_syls = load_unihan_ext_syllables(unihan_ext_path)
    dict_pinyins = load_mozillazg_pinyins(mz_py)

    mmah_strokes = load_graphics(mmah_g)
    anim_strokes = load_graphics(anim_g)

    # Merge: AnimCJK ZhHans primary (audited PRC simplified stroke order), MMAH fallback for extra chars
    cjk_merged = dict(mmah_strokes)
    cjk_merged.update(anim_strokes)

    raw_templates = []
    tghz_hits = {1: 0, 2: 0, 3: 0}
    ext_cjk_count = 0

    for ch in sorted(cjk_merged.keys(), key=lambda c: ord(c)):
        cp = ord(ch)
        is_han = (0x3400 <= cp <= 0x9FFF) or (0x20000 <= cp <= 0x2CEAF) or cp in (0x3007, 0x3005)
        if not is_han:
            continue
        strokes = cjk_merged[ch]
        if not strokes or len(strokes) > 40:
            continue
        tghz_info = tghz.get(ch)
        if tghz_info:
            idx, level, _pys = tghz_info
            tghz_hits[level] += 1
            cat = level  # 1, 2, or 3
            default_prior = 1300 if level == 1 else (900 if level == 2 else 550)
        else:
            ext_cjk_count += 1
            cat = CAT_CJK_EXT
            default_prior = 120

        prior = lex_scores.get(ch, default_prior)
        # Ensure TGHZ L1/L2 keep healthy floor even if lexicon score is missing
        if cat == CAT_TGHZ_L1:
            prior = max(prior, 750)
        elif cat == CAT_TGHZ_L2:
            prior = max(prior, 450)
        elif cat == CAT_TGHZ_L3:
            prior = max(prior, 250)
        prior = max(0, min(1640, prior))

        reading = choose_primary_reading(ch, tghz_info, dict_pinyins, lex_syls.get(ch) or unihan_syls.get(ch))
        raw_templates.append((ch, reading, prior, cat, 0, strokes))

    non_cjk = build_non_cjk_templates()
    raw_templates.extend(non_cjk)

    # Encode every template and bucket by stroke count (clamped to 1..MAX_STROKE_BUCKET)
    buckets = [[] for _ in range(MAX_STROKE_BUCKET + 1)]
    for text, reading, prior, cat, flags, strokes in raw_templates:
        sc = len(strokes)
        if sc < 1 or sc > 40:
            continue
        aspect_byte, enc_pts, enc_meta = normalize_and_encode(strokes)
        b = min(sc, MAX_STROKE_BUCKET)
        buckets[b].append(
            {
                "text": text,
                "reading": reading,
                "prior": prior,
                "stroke_count": sc,
                "category": cat,
                "aspect": aspect_byte,
                "flags": flags,
                "pts": enc_pts,
                "meta": enc_meta,
            }
        )

    # Sort templates inside each bucket by descending freqPrior then codepoint for cache locality
    ordered = []
    bucket_table = []
    for b in range(MAX_STROKE_BUCKET + 1):
        items = buckets[b]
        items.sort(key=lambda it: (-it["prior"], it["category"], it["flags"], it["text"]))
        start_idx = len(ordered)
        ordered.extend(items)
        bucket_table.append((start_idx, len(items)))

    # Deduplicated UTF-8 string pool
    str_pool = bytearray()
    str_cache = {}

    def intern(s: str):
        if not s:
            return 0, 0
        if s in str_cache:
            return str_cache[s]
        b = s.encode("utf-8")
        if len(b) > 255:
            b = b[:255]
        off = len(str_pool)
        str_pool.extend(b)
        str_cache[s] = (off, len(b))
        return off, len(b)

    # Assemble binary blobs
    template_blob = bytearray()
    points_blob = bytearray()
    meta_blob = bytearray()
    total_strokes = 0

    for it in ordered:
        stroke_start = total_strokes
        t_off, t_len = intern(it["text"])
        r_off, r_len = intern(it["reading"])
        template_blob.extend(
            struct.pack(
                "<IIIHBBBBBB",
                stroke_start,
                t_off,
                r_off,
                it["prior"],
                it["stroke_count"],
                t_len,
                r_len,
                it["category"],
                it["aspect"],
                it["flags"],
            )
        )
        for q_pts in it["pts"]:
            for qx, qy in q_pts:
                points_blob.append(qx)
                points_blob.append(qy)
        for d, a, t, st in it["meta"]:
            meta_blob.extend(bytes((d, a, t, st)))
        total_strokes += it["stroke_count"]

    # Pad string pool to 4-byte alignment
    while len(str_pool) % 4 != 0:
        str_pool.append(0)

    bucket_blob = bytearray()
    for st, cnt in bucket_table:
        bucket_blob.extend(struct.pack("<II", st, cnt))

    header_size = 64
    bucket_off = header_size
    template_off = bucket_off + len(bucket_blob)
    points_off = template_off + len(template_blob)
    meta_off = points_off + len(points_blob)
    str_off = meta_off + len(meta_blob)

    assert bucket_off % 4 == 0
    assert template_off % 4 == 0
    assert points_off % 4 == 0
    assert meta_off % 4 == 0
    assert str_off % 4 == 0

    header = struct.pack(
        "<4s12I12x",
        b"MSTK",
        1,  # version
        POINTS_PER_STROKE,
        MAX_STROKE_BUCKET,
        len(ordered),
        total_strokes,
        len(str_pool),
        0,  # flags
        bucket_off,
        template_off,
        points_off,
        meta_off,
        str_off,
    )
    assert len(header) == header_size

    os.makedirs(os.path.dirname(args.output), exist_ok=True)
    with open(args.output, "wb") as f:
        f.write(header)
        f.write(bucket_blob)
        f.write(template_blob)
        f.write(points_blob)
        f.write(meta_blob)
        f.write(str_pool)

    file_size = os.path.getsize(args.output)
    tghz_total = sum(tghz_hits.values())
    unique_non_cjk = len({t[0] for t in non_cjk})
    print(f"Built {args.output}")
    print(f"  Size:          {file_size:,} bytes ({file_size / (1024 * 1024):.3f} MiB)")
    print(f"  Templates:     {len(ordered):,} total ({total_strokes:,} strokes)")
    print(f"  TGHZ-8105:     {tghz_total:,}/8,105 (L1={tghz_hits[1]}/3500, L2={tghz_hits[2]}/3000, L3={tghz_hits[3]}/1605)")
    print(f"  Ext/Trad CJK:  {ext_cjk_count:,}")
    print(f"  Non-CJK:       {unique_non_cjk} unique chars ({len(non_cjk)} multi-style templates: digits/Latin/punct)")
    print(f"  String pool:   {len(str_pool):,} bytes")


if __name__ == "__main__":
    main()
