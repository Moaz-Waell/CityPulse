"""P0-03 spike: draw synthetic Egyptian-ID-like test cards (R2).

Everything on the cards is INVENTED (names drawn at random from generic word lists, invented
streets, an invented number). The cards carry a "synthetic test card" header instead of any
official wording or emblem, and the face area is a drawn silhouette, never a photo.

The card data is derived from a fixed seed, so ``ocr_probe.py`` gets the ground truth by calling
``card_data()`` with the same seed; no label files are written.

Runs inside a spike image (needs Pillow with raqm + FriBiDi and the Noto Arabic fonts):
    bash run_spike.sh cp-cv-314 --generate
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

SEED = 20261203
CARD_W, CARD_H = 856, 540  # ID-1 aspect ratio (85.6 x 54 mm at 10 px/mm)
CANVAS_W, CANVAS_H = 1000, 700  # "photo" around the card, so the probe has to find + deskew it
CARD_FILL = (238, 241, 233)
CANVAS_FILL = (70, 74, 80)
INK = (25, 25, 30)

# Regions on the upright card (x0, y0, x1, y1) in card pixels; the OCR probe crops these.
FRONT_NAME_BOX = (270, 100, 836, 225)
FRONT_NUMBER_BOX = (270, 400, 836, 490)
BACK_NUMBER_BOX = (270, 100, 836, 200)  # below the header line

ARABIC_INDIC = str.maketrans("0123456789", "".join(chr(0x0660 + i) for i in range(10)))
# Noto Naskh Arabic has no ASCII "-" or "/" glyph (they render as boxes): use Arabic punctuation.
ARABIC_COMMA = chr(0x060C)
ARABIC_DATE_SEPARATOR = chr(0x060D)

_FONT_DIR = Path("/usr/share/fonts/truetype/noto")
_FONT_BOLD = _FONT_DIR / "NotoNaskhArabic-Bold.ttf"
_FONT_REGULAR = _FONT_DIR / "NotoNaskhArabic-Regular.ttf"
_FONT_LATIN = _FONT_DIR / "NotoSans-Regular.ttf"

# Generic Arabic given names / words; combinations are random, so no card names a real person.
_FIRST_FEMALE = ["سلمى", "مريم", "نور", "ليلى", "هدى", "رنا"]
_FIRST_MALE = ["يوسف", "كريم", "آدم", "عمر", "ياسين", "حسام"]
_FATHERS = ["سامح", "طارق", "وليد", "هشام", "ماجد", "رامي", "شريف", "عادل"]
_FAMILIES = ["الشناوي", "البنا", "النجار", "الصاوي", "الفيومي", "العطار", "الدسوقي"]
_STREETS = ["شارع الياسمين", "شارع النخيل", "شارع الزيتون", "شارع الريحان", "شارع اللوتس"]
_DISTRICTS = ["حي الواحة", "حي الفيروز", "حي السنابل", "حي الربيع"]
_CITIES = ["المنصورة", "طنطا", "أسيوط", "الإسماعيلية", "دمياط"]
_JOBS = ["مهندس برمجيات", "معلم", "محاسب", "طبيب", "مصمم"]
# Governorate codes as used in the National ID layout (digits 8-9).
_GOVERNORATES = ["01", "02", "03", "04", "11", "12", "13", "14", "15", "16", "17", "18", "19",
                 "21", "22", "23", "24", "25", "26", "27", "28", "29", "31", "32", "33", "34",
                 "35", "88"]  # fmt: skip
# Unofficial weighted checksum. The real check-digit algorithm is not public, so digit 14 is a
# documented PLACEHOLDER that only makes the number self-consistent for tests.
_CHECK_WEIGHTS = (2, 7, 6, 5, 4, 3, 2, 7, 6, 5, 4, 3, 2)


@dataclass(frozen=True)
class Variant:
    angle_deg: float
    blur_radius: float
    noise_sigma: float


# Index 1 = clean, 2 = rotated + blurred, 3 = rotated + noisy (R2 "mild variants").
VARIANTS = {
    1: Variant(angle_deg=0.0, blur_radius=0.0, noise_sigma=0.0),
    2: Variant(angle_deg=3.0, blur_radius=1.2, noise_sigma=0.0),
    3: Variant(angle_deg=-4.0, blur_radius=0.6, noise_sigma=10.0),
}


@dataclass(frozen=True)
class CardData:
    index: int
    first_name: str
    rest_of_name: str
    street: str
    district_city: str
    job: str
    gender_ar: str
    expiry: str  # YYYY/MM/DD
    national_id: str  # 14 ASCII digits

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.rest_of_name}"


def check_digit(first13: str) -> str:
    total = sum(int(d) * w for d, w in zip(first13, _CHECK_WEIGHTS, strict=True))
    return str((11 - total % 11) % 10)


def make_national_id(rng: np.random.Generator, *, male: bool) -> str:
    """Century digit + YYMMDD + governorate + 4-digit sequence (odd = male) + check digit."""
    year = int(rng.integers(1965, 2006))
    month = int(rng.integers(1, 13))
    day = int(rng.integers(1, 29))
    century = "2" if year < 2000 else "3"
    gov = _GOVERNORATES[int(rng.integers(len(_GOVERNORATES)))]
    seq = int(rng.integers(0, 500)) * 2 + (1 if male else 2)  # 1..1000, parity = gender
    first13 = f"{century}{year % 100:02d}{month:02d}{day:02d}{gov}{seq:04d}"
    return first13 + check_digit(first13)


def _pick(rng: np.random.Generator, items: list[str]) -> str:
    return items[int(rng.integers(len(items)))]


def card_data(seed: int = SEED, count: int = 3) -> list[CardData]:
    """Ground truth for cards 1..count. Same seed -> same cards (used by ocr_probe.py)."""
    rng = np.random.default_rng(seed)
    cards = []
    for index in range(1, count + 1):
        male = bool(rng.integers(2))
        first = _pick(rng, _FIRST_MALE if male else _FIRST_FEMALE)
        rest = f"{_pick(rng, _FATHERS)} {_pick(rng, _FATHERS)} {_pick(rng, _FAMILIES)}"
        street = f"{_pick(rng, _STREETS)} {int(rng.integers(1, 120))}".translate(ARABIC_INDIC)
        district_city = f"{_pick(rng, _DISTRICTS)}{ARABIC_COMMA} {_pick(rng, _CITIES)}"
        exp_y, exp_m, exp_d = (
            int(rng.integers(lo, hi)) for lo, hi in ((2027, 2034), (1, 13), (1, 29))
        )
        expiry = f"{exp_y}/{exp_m:02d}/{exp_d:02d}"
        cards.append(
            CardData(
                index=index,
                first_name=first,
                rest_of_name=rest,
                street=street,
                district_city=district_city,
                job=_pick(rng, _JOBS),
                gender_ar="ذكر" if male else "أنثى",
                expiry=expiry,
                national_id=make_national_id(rng, male=male),
            )
        )
    return cards


def _font(path: Path, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(path), size, layout_engine=ImageFont.Layout.RAQM)


def _rtl(
    draw: ImageDraw.ImageDraw, right: int, top: int, text: str, font: ImageFont.FreeTypeFont
) -> None:
    """Draw right-aligned, right-to-left Arabic text whose box ends at x=right."""
    x0, _, x1, _ = draw.textbbox((0, 0), text, font=font, direction="rtl", language="ar")
    draw.text(
        (right - (x1 - x0) - x0, top), text, font=font, fill=INK, direction="rtl", language="ar"
    )


def _blank_card() -> tuple[Image.Image, ImageDraw.ImageDraw]:
    card = Image.new("RGB", (CARD_W, CARD_H), CARD_FILL)
    draw = ImageDraw.Draw(card)
    draw.rounded_rectangle(
        (6, 6, CARD_W - 7, CARD_H - 7), radius=24, outline=(160, 170, 150), width=3
    )
    _rtl(draw, CARD_W - 30, 22, "بطاقة اختبار اصطناعية", _font(_FONT_BOLD, 26))
    draw.text(
        (30, CARD_H - 34),
        "SYNTHETIC TEST CARD - NOT A REAL ID",
        font=_font(_FONT_LATIN, 16),
        fill=(120, 120, 120),
    )
    return card, draw


def render_front(data: CardData) -> Image.Image:
    card, draw = _blank_card()
    # Silhouette placeholder instead of a face photo.
    draw.rectangle((40, 100, 240, 370), fill=(205, 210, 200), outline=(150, 150, 150), width=2)
    draw.ellipse((95, 135, 185, 235), fill=(160, 165, 158))
    draw.pieslice((60, 250, 220, 420), start=180, end=360, fill=(160, 165, 158))
    _rtl(draw, CARD_W - 30, 105, data.first_name, _font(_FONT_BOLD, 40))
    _rtl(draw, CARD_W - 30, 162, data.rest_of_name, _font(_FONT_BOLD, 36))
    _rtl(draw, CARD_W - 30, 250, data.street, _font(_FONT_REGULAR, 28))
    _rtl(draw, CARD_W - 30, 295, data.district_city, _font(_FONT_REGULAR, 28))
    _rtl(draw, CARD_W - 30, 410, data.national_id.translate(ARABIC_INDIC), _font(_FONT_BOLD, 48))
    return card


def render_back(data: CardData) -> Image.Image:
    card, draw = _blank_card()
    _rtl(draw, CARD_W - 30, 110, data.national_id.translate(ARABIC_INDIC), _font(_FONT_BOLD, 48))
    _rtl(draw, CARD_W - 30, 230, f"المهنة: {data.job}", _font(_FONT_REGULAR, 30))
    _rtl(draw, CARD_W - 30, 285, f"النوع: {data.gender_ar}", _font(_FONT_REGULAR, 30))
    _rtl(
        draw,
        CARD_W - 30,
        340,
        f"تنتهي في: {data.expiry.replace('/', ARABIC_DATE_SEPARATOR).translate(ARABIC_INDIC)}",
        _font(_FONT_REGULAR, 30),
    )
    return card


def photograph(card: Image.Image, variant: Variant, rng: np.random.Generator) -> Image.Image:
    """Place the card on a darker background, then rotate / blur / add noise."""
    canvas = Image.new("RGB", (CANVAS_W, CANVAS_H), CANVAS_FILL)
    canvas.paste(card, ((CANVAS_W - CARD_W) // 2, (CANVAS_H - CARD_H) // 2))
    if variant.angle_deg:
        canvas = canvas.rotate(
            variant.angle_deg, resample=Image.Resampling.BICUBIC, fillcolor=CANVAS_FILL
        )
    if variant.blur_radius:
        canvas = canvas.filter(ImageFilter.GaussianBlur(variant.blur_radius))
    if variant.noise_sigma:
        arr = np.asarray(canvas).astype(np.float32)
        arr += rng.normal(0.0, variant.noise_sigma, arr.shape)
        canvas = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
    return canvas


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True, help="output folder")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    noise_rng = np.random.default_rng(SEED + 1)
    for data in card_data():
        variant = VARIANTS[data.index]
        for side, render in (("front", render_front), ("back", render_back)):
            image = photograph(render(data), variant, noise_rng)
            path = args.out / f"synthetic_id_{side}_{data.index}.png"
            image.save(path, optimize=True)
            print(f"wrote {path.name}")


if __name__ == "__main__":
    main()
