"""Генерирует баннеры экранов бота, аватар и картинку описания в стиле сайта.

Запуск из каталога bot/:  python tools/make_banners.py
Результат: bot/assets/banners/*.png (1280×640), bot/assets/avatar.png (640×640),
bot/assets/description.png (640×360). Нужны Pillow и шрифт Bahnschrift (Windows).
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
BANNERS = ASSETS / "banners"
LOGO = ROOT.parent / "infra" / "ru-sub" / "subproxy" / "site" / "logo-mark.png"
FONT = Path(r"C:\Windows\Fonts\bahnschrift.ttf")

BG = (7, 7, 7)
WHITE = (255, 255, 255)
GREY = (160, 160, 160)
DIM = (110, 110, 110)

# экран → (заголовок, подзаголовок)
SCREENS = {
    "menu": ("Climb", "Подключение к удалённым серверам"),
    "plans": ("Тарифы", "От 120 ₽ в месяц, до 3 устройств"),
    "subscription": ("Моя подписка", "Срок, устройства, продление"),
    "key": ("Мой ключ", "Скопируйте и вставьте в приложение"),
    "howto": ("Как подключить", "Android, iPhone, Windows"),
    "trial": ("Пробный период", "5 дней бесплатно"),
    "paid": ("Оплата получена", "Подписка продлена"),
    "bonus": ("Бонус", "+5 дней за подписку на канал"),
}
# Баннер «Оплата получена» шлёт бэкенд (уведомление о платеже), поэтому копия лежит и у него.
BACKEND_PAID = ROOT.parent / "backend" / "app" / "assets" / "paid.png"


def font(size: int, weight: str = "Bold") -> ImageFont.FreeTypeFont:
    f = ImageFont.truetype(str(FONT), size)
    try:
        f.set_variation_by_name(weight)
    except (OSError, ValueError):
        pass
    return f


def glow_background(w: int, h: int, cx: int, cy: int, r: int, strength: int = 80) -> Image.Image:
    """Чёрный фон с мягким серым свечением вокруг точки (как на сайте)."""
    img = Image.new("RGB", (w, h), BG)
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).ellipse((cx - r, cy - r, cx + r, cy + r), fill=strength)
    mask = mask.filter(ImageFilter.GaussianBlur(r * 0.45))
    return Image.composite(Image.new("RGB", (w, h), (58, 58, 62)), img, mask)


def ring(img: Image.Image, cx: int, cy: int, r: int, alpha: int = 24) -> Image.Image:
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(layer).ellipse(
        (cx - r, cy - r, cx + r, cy + r), outline=(255, 255, 255, alpha), width=2
    )
    return Image.alpha_composite(img.convert("RGBA"), layer).convert("RGB")


def logo(width: int) -> Image.Image:
    mark = Image.open(LOGO).convert("RGBA")
    # У исходника полупрозрачный «призрак» прямоугольника от старого фона: срезаем слабую альфу.
    alpha = mark.getchannel("A").point(lambda a: 0 if a < 20 else a)
    mark.putalpha(alpha)
    mark = mark.crop(mark.getbbox())
    return mark.resize((width, round(mark.height * width / mark.width)), Image.LANCZOS)


def fit(
    draw: ImageDraw.ImageDraw, text: str, size: int, max_w: int, weight: str = "Bold"
) -> ImageFont.FreeTypeFont:
    """Подбирает размер шрифта, чтобы строка влезла по ширине."""
    while size > 20:
        f = font(size, weight)
        if draw.textlength(text, font=f) <= max_w:
            return f
        size -= 4
    return font(size, weight)


def banner(key: str, title: str, subtitle: str) -> Path:
    w, h = 1280, 640
    img = glow_background(w, h, 300, 320, 330)
    img = ring(img, 300, 320, 290)
    mark = logo(220)
    img.paste(mark, (300 - mark.width // 2, 320 - mark.height // 2 - 30), mark)
    draw = ImageDraw.Draw(img)
    # маленький вордмарк под знаком
    wm = font(44, "Bold")
    draw.text((300 - draw.textlength("climb", font=wm) / 2, 420), "climb", font=wm, fill=WHITE)

    x0 = 600
    tf = fit(draw, title, 104, w - x0 - 70)
    th = tf.getbbox(title)[3]
    draw.text((x0, 300 - th), title, font=tf, fill=WHITE)
    sf = fit(draw, subtitle, 38, w - x0 - 70, "SemiBold")
    draw.text((x0, 332), subtitle, font=sf, fill=GREY)
    draw.text(
        (w - 70 - draw.textlength("makefuture.space", font=font(24, "Regular")), h - 56),
        "makefuture.space",
        font=font(24, "Regular"),
        fill=DIM,
    )

    out = BANNERS / f"{key}.png"
    img.save(out, optimize=True)
    return out


def avatar() -> Path:
    s = 640
    img = glow_background(s, s, s // 2, s // 2 - 20, 300, 90)
    mark = logo(300)
    img.paste(mark, (s // 2 - mark.width // 2, s // 2 - mark.height // 2 - 50), mark)
    draw = ImageDraw.Draw(img)
    f = font(92, "Bold")
    draw.text((s / 2 - draw.textlength("climb", font=f) / 2, 440), "climb", font=f, fill=WHITE)
    out = ASSETS / "avatar.png"
    img.save(out, optimize=True)
    return out


def description_picture() -> Path:
    w, h = 640, 360
    img = glow_background(w, h, w // 2, 160, 220, 80)
    mark = logo(120)
    img.paste(mark, (w // 2 - mark.width // 2, 75), mark)
    draw = ImageDraw.Draw(img)
    f = font(58, "Bold")
    draw.text((w / 2 - draw.textlength("climb", font=f) / 2, 212), "climb", font=f, fill=WHITE)
    sub = "Подключение к удалённым серверам"
    sf = font(22, "SemiBold")
    draw.text((w / 2 - draw.textlength(sub, font=sf) / 2, 290), sub, font=sf, fill=GREY)
    out = ASSETS / "description.png"
    img.save(out, optimize=True)
    return out


def main() -> None:
    BANNERS.mkdir(parents=True, exist_ok=True)
    for key, (title, subtitle) in SCREENS.items():
        print(banner(key, title, subtitle))
    BACKEND_PAID.parent.mkdir(parents=True, exist_ok=True)
    BACKEND_PAID.write_bytes((BANNERS / "paid.png").read_bytes())
    print(BACKEND_PAID)
    print(avatar())
    print(description_picture())


if __name__ == "__main__":
    main()
