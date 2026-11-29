"""Текст поверх рилса: плашки по таймингу бита, 1080x1920, звук из исходника.

Запуск: python3 overlay.py <видео> <config.json> <выход.mp4> [--frames t1,t2,...]
--frames: вместо видео сохранить кадры в этих секундах (проверка вёрстки).

config.json:
{"pills": [{"t0": 0, "t1": 1.73, "text": "ДО"}],
 "cards": [{"t0": 0, "t1": 3.36, "small": "сушка подопечного", "big": "Минус *13 кг* за 3 месяца"}]}
В big звёздочками выделяется акцентный цвет. Безопасная зона Instagram: y 250-1580, x 60-960.
"""
import json, subprocess, sys
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1080, 1920, 30
F = '/usr/share/fonts/opentype/inter/'
BIG = ImageFont.truetype(F + 'InterDisplay-Black.otf', 84)
SMALL = ImageFont.truetype(F + 'Inter-SemiBold.otf', 44)
PILL = ImageFont.truetype(F + 'InterDisplay-Black.otf', 50)
NAVY, ACC, TXT, SOFT = (16, 32, 51), (255, 159, 90), (255, 255, 255), (196, 211, 228)
X0, TOP, BOTTOM, MAXW, PAD = 60, 372, 1560, 900, 34


def runs(s):
    """'а *б* в' -> [('а ', TXT), ('б', ACC), (' в', TXT)]"""
    out, acc = [], False
    for i, part in enumerate(s.split('*')):
        if part:
            out.append((part, ACC if i % 2 else TXT))
    return out


def words_of(s):
    """Слова с цветными кусками: '*93 кг*, потом' -> [[('93',A)], [('кг',A),(',',T)], [('потом',T)]]"""
    words, cur = [], []
    for txt, col in runs(s):
        parts = txt.split(' ')
        for k, p in enumerate(parts):
            if k > 0 and cur:
                words.append(cur); cur = []
            if p:
                cur.append((p, col))
    if cur:
        words.append(cur)
    return words


def wlen(font, line):
    return font.getlength(' '.join(''.join(p for p, _ in w) for w in line))


def wrap_runs(s, font, maxw):
    """'|' в тексте = принудительный перенос."""
    lines = []
    for chunk in s.split('|'):
        cur = []
        for w in words_of(chunk.strip()):
            if cur and wlen(font, cur + [w]) > maxw:
                lines.append(cur); cur = [w]
            else:
                cur.append(w)
        if cur:
            lines.append(cur)
    return lines


def card_img(c):
    inner = MAXW - 2 * PAD
    small = c.get('small', '')
    big = wrap_runs(c['big'], BIG, inner)
    sh = 60 if small else 0
    lh = 96
    w = max([SMALL.getlength(small)] + [wlen(BIG, l) for l in big]) + 2 * PAD
    h = PAD + sh + lh * len(big) + PAD - 8
    im = Image.new('RGBA', (int(w), int(h)), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, w - 1, h - 1], 30, fill=NAVY + (226,))
    d.rounded_rectangle([0, 0, 10, h - 1], 5, fill=ACC + (255,))
    y = PAD - 6
    if small:
        d.text((PAD, y), small, font=SMALL, fill=SOFT); y += sh
    for l in big:
        x = PAD
        for k, word in enumerate(l):
            for part, col in word:
                d.text((x, y), part, font=BIG, fill=col); x += BIG.getlength(part)
            if k < len(l) - 1:
                x += BIG.getlength(' ')
        y += lh
    return im


def pill_img(text):
    w = int(PILL.getlength(text)) + 52; h = 78
    im = Image.new('RGBA', (w, h), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, w - 1, h - 1], 26, fill=ACC + (255,))
    d.text((26, 9), text, font=PILL, fill=NAVY)
    return im


def ease(p):
    p = max(0.0, min(1.0, p)); return 1 - (1 - p) ** 3


def blur_people(frame, t, cfg):
    """Посторонние на заднем плане: размытие прямоугольника с мягким краем. box в пикселях 1080x1920."""
    from PIL import ImageFilter
    for b in cfg.get('blur', []):
        if b['t0'] <= t < b['t1']:
            x0, y0, x1, y1 = b['box']
            m = Image.new('L', frame.size, 0); ImageDraw.Draw(m).rounded_rectangle([x0, y0, x1, y1], 40, fill=255)
            m = m.filter(ImageFilter.GaussianBlur(18))
            if b.get('protect', True):  # главного героя не размываем: маска фигуры MediaPipe, с запасом по краю
                import os
                from PIL import ImageChops
                sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'content', 'carousels', 'img'))
                import glow
                small = frame.convert('RGB').resize((540, 960))
                mask, _ = glow.pose(small)
                if mask is not None:
                    sm = Image.fromarray((mask.clip(0, 1) * 255).astype('uint8')).resize(frame.size, Image.BILINEAR)
                    sm = sm.point(lambda v: 255 if v > 60 else 0).filter(ImageFilter.MaxFilter(31)).filter(ImageFilter.GaussianBlur(10))
                    m = ImageChops.subtract(m, sm)
            frame = Image.composite(frame.filter(ImageFilter.GaussianBlur(b.get('r', 16))), frame, m)
    return frame


def compose(frame, t, cfg, cache):
    frame = blur_people(frame, t, cfg)
    for kind, items in (('pill', cfg.get('pills', [])), ('card', cfg.get('cards', []))):
        for i, it in enumerate(items):
            if not (it['t0'] <= t < it['t1']):
                continue
            key = (kind, i)
            if key not in cache:
                cache[key] = pill_img(it['text']) if kind == 'pill' else card_img(it)
            im = cache[key]
            p = ease((t - it['t0']) / 0.18)
            a = im.copy(); a.putalpha(a.getchannel('A').point(lambda v: int(v * p)))
            if kind == 'pill':
                frame.alpha_composite(a, (X0, 270 + int((1 - p) * -20)))
            elif it.get('pos') == 'top':  # под плашкой-пилюлей, над головой
                frame.alpha_composite(a, (X0, TOP + int((1 - p) * -30)))
            else:
                frame.alpha_composite(a, (X0, BOTTOM - im.size[1] + int((1 - p) * 40)))
    return frame


def main():
    src, cfgp, out = sys.argv[1:4]
    cfg = json.load(open(cfgp, encoding='utf-8'))
    frames = None
    if '--frames' in sys.argv:
        frames = [float(x) for x in sys.argv[sys.argv.index('--frames') + 1].split(',')]
    dec = subprocess.Popen(['ffmpeg', '-v', 'error', '-i', src, '-vf', f'scale={W}:{H}:flags=lanczos,fps={FPS}',
                            '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], stdout=subprocess.PIPE)
    enc = None
    if frames is None:
        enc = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}',
                                '-r', str(FPS), '-i', '-', '-i', src, '-map', '0:v', '-map', '1:a', '-c:v', 'libx264',
                                '-preset', 'slow', '-crf', '17', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '192k',
                                '-shortest', '-movflags', '+faststart', out], stdin=subprocess.PIPE)
    cache, n = {}, 0
    while True:
        buf = dec.stdout.read(W * H * 3)
        if len(buf) < W * H * 3:
            break
        t = n / FPS; n += 1
        if frames is not None and not any(abs(t - x) < 0.5 / FPS for x in frames):
            continue
        fr = compose(Image.frombytes('RGB', (W, H), buf).convert('RGBA'), t, cfg, cache).convert('RGB')
        if frames is not None:
            fr.save(f'{out}_{t:.2f}.jpg', quality=90)
        else:
            enc.stdin.write(fr.tobytes())
    if enc:
        enc.stdin.close(); enc.wait()
    print('frames', n)


if __name__ == '__main__':
    main()
