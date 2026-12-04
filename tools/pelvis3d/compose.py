"""Слайды 1080x1350 из рендеров render_pelvis.py: ориентиры, линия между остями, горизонталь, угол, ось вращения.

Запуск: python3 compose.py <папка с tilt_*.png/json> <выходная папка>
"""
import json, math, sys, os
from PIL import Image, ImageDraw, ImageFont, ImageFilter

SRC, OUT = sys.argv[1], sys.argv[2]
os.makedirs(OUT, exist_ok=True)
W, H, OY = 1080, 1350, 250  # рендер 1080x1080 ставим с отступом сверху под заголовок
F = '/usr/share/fonts/opentype/inter/'
T_BIG = ImageFont.truetype(F + 'InterDisplay-Black.otf', 76)
T_SUB = ImageFont.truetype(F + 'InterDisplay-Black.otf', 52)
T_LBL = ImageFont.truetype(F + 'Inter-SemiBold.otf', 30)
T_NICK = ImageFont.truetype(F + 'Inter-SemiBold.otf', 34)
T_FOOT = ImageFont.truetype(F + 'Inter-SemiBold.otf', 24)
T_ANG = ImageFont.truetype(F + 'InterDisplay-Black.otf', 46)
NAVY, ACC, TXT, SOFT, MUTED = (16, 32, 51), (255, 159, 90), (255, 255, 255), (196, 211, 228), (120, 140, 165)
BG = os.path.join(os.path.dirname(__file__), '..', '..', 'content', 'carousels', 'img', 'src', 'bg_grid.jpg')

SLIDES = {
    'p20': ('Передний наклон', '20 градусов'),
    'p7': ('Нейтральное положение', '7 градусов'),
    'm6': ('Задний наклон', '6 градусов'),
}


def P(pts, k):
    x, y = pts[k][:2]
    return x * 1080, y * 1080 + OY


def dashed(d, a, b, col, w=4, dash=18, gap=12):
    L = math.dist(a, b); n = int(L // (dash + gap)) + 1
    for i in range(n):
        t0 = i * (dash + gap) / L; t1 = min(1, (i * (dash + gap) + dash) / L)
        d.line([(a[0] + (b[0] - a[0]) * t0, a[1] + (b[1] - a[1]) * t0), (a[0] + (b[0] - a[0]) * t1, a[1] + (b[1] - a[1]) * t1)], fill=col, width=w)


def pill(d, x, y, lines, anchor='l'):
    w = max(T_LBL.getlength(s) for s in lines) + 32; h = 40 * len(lines) + 18
    x0 = x if anchor == 'l' else x - w
    d.rounded_rectangle([x0, y, x0 + w, y + h], 18, fill=NAVY + (235,), outline=ACC + (255,), width=2)
    for i, s in enumerate(lines):
        d.text((x0 + 16, y + 10 + 40 * i), s, font=T_LBL, fill=TXT)
    return x0, y, x0 + w, y + h


def slide(tag):
    meta = json.load(open(f'{SRC}/tilt_{tag}.json')); pts = meta['pts']
    bg = Image.open(BG).convert('RGB').resize((W, H), Image.LANCZOS).convert('RGBA')
    r = Image.open(f'{SRC}/tilt_{tag}.png').convert('RGBA')
    # мягкая тень под костями
    sh = Image.new('RGBA', r.size, (0, 0, 0, 0)); sh.putalpha(r.getchannel('A').point(lambda v: int(v * 0.45)))
    bg.alpha_composite(sh.filter(ImageFilter.GaussianBlur(18)), (14, OY + 18))
    bg.alpha_composite(r, (0, OY))
    # затемнение низа (бедро уходит за край)
    fade = Image.new('RGBA', (W, 260), NAVY + (0,)); fd = ImageDraw.Draw(fade)
    for i in range(260):
        fd.line([(0, i), (W, i)], fill=NAVY + (int(255 * (i / 260) ** 1.6),))
    bg.alpha_composite(fade, (0, H - 260))
    ov = Image.new('RGBA', (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(ov)
    asis, psis, hor, hip = P(pts, 'L_asis'), P(pts, 'L_psis'), P(pts, 'L_psis_h'), P(pts, 'L_head')
    # горизонталь от задней ости вперёд и линия к передней ости (с продлением)
    dashed(d, psis, (max(40, hor[0]), hor[1]), SOFT + (230,), 4)
    ext = (asis[0] + (asis[0] - psis[0]) * 0.12, asis[1] + (asis[1] - psis[1]) * 0.12)
    d.line([psis, ext], fill=ACC + (255,), width=7)
    # дуга угла в вершине задней ости, между горизонталью (влево) и линией к передней ости
    ang = meta['angle']; R = 170
    a_line = math.degrees(math.atan2(asis[1] - psis[1], asis[0] - psis[0]))  # экранный угол, 180 = влево
    a0, a1 = sorted([180.0, a_line % 360])
    d.arc([psis[0] - R, psis[1] - R, psis[0] + R, psis[1] + R], a0, a1, fill=ACC + (255,), width=6)
    num = f'{abs(ang):g}'
    tw = T_ANG.getlength(num)
    if abs(ang) >= 12:  # широкий угол: цифра внутри сектора
        mid = math.radians((a0 + a1) / 2); lx = psis[0] + (R + 52) * math.cos(mid); ly = psis[1] + (R + 52) * math.sin(mid) - 30
    else:  # узкий угол: цифра у конца дуги, с той стороны горизонтали, где сектора нет
        lx = psis[0] - R - tw / 2 - 18
        ly = psis[1] - 66 if asis[1] > psis[1] else psis[1] + 14
    d.text((lx - tw / 2, ly), num, font=T_ANG, fill=ACC)
    # центр вращения: головка бедренной кости
    d.ellipse([hip[0] - 16, hip[1] - 16, hip[0] + 16, hip[1] + 16], outline=TXT + (255,), width=4)
    d.line([hip[0] - 28, hip[1], hip[0] + 28, hip[1]], fill=TXT + (255,), width=3)
    d.line([hip[0], hip[1] - 28, hip[0], hip[1] + 28], fill=TXT + (255,), width=3)
    pill(d, hip[0] + 60, hip[1] + 40, ['ось вращения:', 'тазобедренные суставы'])
    # ориентиры
    for p in (asis, psis):
        d.ellipse([p[0] - 15, p[1] - 15, p[0] + 15, p[1] + 15], fill=ACC + (255,), outline=TXT + (255,), width=4)
    pill(d, max(40, asis[0] - 150), asis[1] + 40, ['передняя верхняя', 'подвздошная ость'])
    bx = pill(d, min(W - 40, psis[0] + 120), psis[1] - 150, ['задняя верхняя', 'подвздошная ость'], anchor='r')
    # заголовок
    title, sub = SLIDES[tag]
    d.text((60, 100), '@miko_oloo', font=T_NICK, fill=SOFT)
    d.text((60, 150), title, font=T_BIG, fill=TXT)
    d.text((60, 240), sub, font=T_SUB, fill=ACC)
    d.text((60, H - 56), '3D-модель: BodyParts3D, CC BY-SA 2.1 JP', font=T_FOOT, fill=MUTED)
    bg.alpha_composite(ov)
    bg.convert('RGB').save(f'{OUT}/pelvis_{tag}.png')
    return bg.convert('RGB')


ims = [slide(t) for t in ('p20', 'p7', 'm6')]
sheet = Image.new('RGB', (3 * 540 + 40, 675), 'white')
for i, im in enumerate(ims):
    sheet.paste(im.resize((540, 675), Image.LANCZOS), (i * 560, 0))
sheet.save(f'{OUT}/pelvis_3tilts_sheet.jpg', quality=90)
print('ok')
