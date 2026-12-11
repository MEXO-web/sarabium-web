"""Painted shop sign boards, rendered with real Arabic shaping (Pillow + libraqm)."""
import os, math, hashlib
from PIL import Image, ImageDraw, ImageFont

import os as _os
D = _os.environ.get('SARABIUM_DIR') or (_os.path.dirname(_os.path.abspath(__file__)) + '/')
OUT = D + 'signs/'
os.makedirs(OUT, exist_ok=True)
FONTS = ['/usr/share/fonts/truetype/noto/NotoSansArabic-Bold.ttf',
         '/usr/share/fonts/truetype/noto/NotoKufiArabic-Bold.ttf',
         '/usr/share/fonts/truetype/noto/NotoNaskhArabic-Bold.ttf',
         '/usr/share/fonts/truetype/noto/NotoSansArabic-SemiBold.ttf']

# (main line, second line) - trades seen along a Delta village street
TRADES = [
    ("كشري أبو أحمد", "أكل شعبي .. طعم أصيل"),
    ("ورشة حدادة", "تصنيع جميع أنواع الحديد"),
    ("مقهى النور", "شاي .. قهوة"),
    ("بقالة الخير", "ألبان وأجبان ومواد غذائية"),
    ("فرن العيش", "عيش بلدي طازج"),
    ("صيدلية الشفاء", "أدوية ومستلزمات طبية"),
    ("حلاق الأسطى رجب", "حلاقة رجالي وأطفال"),
    ("محل الموبايلات", "بيع وصيانة وقطع غيار"),
    ("ورشة نجارة", "موبيليا ومطابخ خشب"),
    ("مطعم الفول والطعمية", "فطار مصري"),
    ("مخبز الحلويات", "كعك وبسكويت"),
    ("ورشة سمكرة ودوكو", "دهان سيارات"),
    ("سوبر ماركت الصفا", "عروض كل يوم"),
    ("جزارة الأمانة", "لحوم بلدي طازة"),
    ("محل أدوات كهربائية", "كل مستلزمات الكهرباء"),
    ("ورشة ألوميتال", "شبابيك وأبواب"),
    ("محل بيع الدواجن", "فراخ بلدي طازة"),
    ("عصائر الأصيل", "قصب وسلاش طازة"),
    ("مكتبة الهدى", "أدوات مدرسية وقرطاسية"),
    ("محل خضار وفاكهة", "طازة كل يوم"),
    ("ورشة خراطة", "قطع غيار ومسبوكات"),
    ("محل أقمشة", "قماش رجالي وحريمي"),
    ("كوافير سمر", "تجميل وعناية"),
    ("مطعم الشرق", "مشويات وطواجن"),
    ("محل لعب أطفال", "هدايا ولعب"),
    ("ورشة ميكانيكا", "صيانة سيارات"),
    ("محل نظارات", "نظارات طبية وشمسية"),
    ("صيدلية الرحمة", "دواء وعلاج"),
    ("محمص ومكسرات", "بندق وفستق"),
    ("محل أدوات منزلية", "أسعار الجملة"),
    ("ورشة رخام", "مطابخ ومداخل"),
    ("محل جزم وأحذية", "أحذية رجالي"),
    ("مكتبة الأمل", "تصوير وطباعة"),
    ("محل عطارة", "أعشاب وتوابل"),
    ("كافيتيريا النخيل", "مشروبات ساخنة وباردة"),
    ("محل مفروشات", "بطاطين وملايات"),
    ("مقاولات وتشطيبات", "طوب وبلاط ومحارة"),
    ("محل غاز", "أنابيب غاز ومواقد"),
    ("مركز صيانة أجهزة", "ثلاجات وغسالات"),
    ("محل حدايد وبويات", "مستلزمات البناء"),
    ("مطعم سمك", "سمك طازة ومشوي"),
    ("محل ورق حائط", "ديكورات وشغل نقاشة"),
    ("بقالة التوفيق", "كل احتياجات البيت"),
    ("محل بيض ولبن", "منتجات طازة"),
    ("ورشة تنجيد", "كنب ومراتب"),
    ("محل قرطاسية", "طباعة وتصوير"),
    ("مركز إنترنت", "خدمات طباعة وأبحاث"),
    ("محل أدوات صيد", "عدة صيد ورحلات"),
    ("فرن الفطير", "فطير مشلتت وسمنة بلدي"),
    ("محل حلويات شرقية", "بسبوسة وكنافة"),
    ("ورشة زجاج", "مرايا وزجاج سيكوريت"),
    ("موبايلات النور", "صيانة فورية"),
    ("صيدلية النيل", "أدوية ومستحضرات"),
    ("محل سباكة", "أدوات صحية وسباكة"),
    ("ورشة حدادة الأمل", "أبواب وشبابيك حديد"),
    ("محل بن", "بن ومحمصة"),
    ("مكتب عقارات", "بيع وإيجار"),
    ("محل ملابس جاهزة", "أزياء رجالي"),
    ("جزارة النور", "لحوم وكبدة"),
    ("محل أدوات مكتبية", "تقفيل شغل وطباعة"),
    ("ورشة كاوتش", "إصلاح وترصيص"),
]
BG = [(0.09, 0.20, 0.40), (0.52, 0.13, 0.10), (0.09, 0.26, 0.16),
      (0.55, 0.36, 0.09), (0.12, 0.12, 0.12), (0.10, 0.30, 0.34),
      (0.30, 0.10, 0.22), (0.62, 0.62, 0.58)]
FG = [(0.96, 0.94, 0.86), (0.97, 0.95, 0.90), (0.95, 0.90, 0.66)]


def _fit(dr, text, font_path, maxw, maxh, start):
    s = start
    while s > 10:
        f = ImageFont.truetype(font_path, s)
        bb = dr.textbbox((0, 0), text, font=f, direction='rtl', language='ar')
        if (bb[2] - bb[0]) <= maxw and (bb[3] - bb[1]) <= maxh:
            return f
        s -= 2
    return ImageFont.truetype(font_path, 10)


# The atlas packs 128 sign faces, so every board draws from this pool and nothing falls
# back to a default face. Two colour styles per trade keeps the trades varied.
POOL = [(i, s) for s in (0, 1) for i in range(len(TRADES))][:128]


def make(i, style, W=1024, H=256):
    """Board for TRADES[i] in colour style `style`. Returns (path, (bg colour))."""
    main, sub = TRADES[i % len(TRADES)]
    # cache key carries the text: editing a TRADES string used to be silently ignored
    # because the old PNG was found on disk and returned as-is.
    name = "%02d_%d_%s" % (i, style, hashlib.md5((main + '|' + sub).encode('utf-8')).hexdigest()[:6])
    p = OUT + name + '.png'
    if os.path.exists(p):
        return p, BG[style % len(BG)]
    bg = BG[style % len(BG)]
    fg = FG[(i + style) % len(FG)]
    im = Image.new('RGB', (W, H), tuple(int(c * 255) for c in bg))
    d = ImageDraw.Draw(im)
    # painted border
    edge = tuple(int(c * 255) for c in tuple(min(1.0, c * 1.6 + 0.10) for c in bg))
    d.rectangle([6, 6, W - 7, H - 7], outline=edge, width=5)
    fp = FONTS[i % len(FONTS)]
    f1 = _fit(d, main, fp, W - 90, int(H * 0.52), 132)
    f2 = ImageFont.truetype(FONTS[0], int(f1.size * 0.36)) if sub else None
    if sub:
        d.text((W - 34, int(H * 0.36)), main, font=f1, fill=tuple(int(c * 255) for c in fg),
               anchor='rm', direction='rtl', language='ar')
        d.text((W - 34, int(H * 0.80)), sub, font=f2, fill=tuple(int(c * 235) for c in fg),
               anchor='rm', direction='rtl', language='ar')
    else:
        d.text((W - 34, H // 2), main, font=f1, fill=tuple(int(c * 255) for c in fg),
               anchor='rm', direction='rtl', language='ar')
    # wear: scuffs and a dark stain at the bottom edge
    import random
    r = random.Random(i * 31 + style)
    for _ in range(26):
        x = r.uniform(0, W); y = r.uniform(0, H); s = r.uniform(3, 22)
        c = tuple(int(v * 255) for v in (bg[0] * r.uniform(0.7, 1.15), bg[1] * r.uniform(0.7, 1.15), bg[2] * r.uniform(0.7, 1.15)))
        d.rectangle([x, y, x + s, y + s * 0.5], fill=c)
    d.rectangle([0, H - 10, W, H], fill=tuple(int(v * 255) for v in tuple(c * 0.72 for c in bg)))
    im.save(p)
    return p, bg
