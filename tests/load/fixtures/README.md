# Load-test fixtures

`report.jpg` is the photo every QA 5.2 report uploads (P3-05). It is **synthetic**: a 640 × 480
colour gradient with a white 40 px grid and a black rectangle, JPEG quality 80, about 51 KB. It has
no person, no place, no EXIF and no GPS tags (Pillow writes no EXIF unless asked to).

It was made with this script (run once; Pillow came from a throwaway environment, so it is not a
project dependency):

```bash
uv run --no-project --with pillow python make_fixture.py tests/load/fixtures/report.jpg
```

```python
import sys
from PIL import Image, ImageDraw

W, H = 640, 480
img = Image.new("RGB", (W, H))
px = img.load()
for y in range(H):
    for x in range(W):
        px[x, y] = ((x * 255) // W, (y * 255) // H, ((x + y) * 3) % 256)
draw = ImageDraw.Draw(img)
for x in range(0, W, 40):
    draw.line([(x, 0), (x, H)], fill=(255, 255, 255), width=2)
for y in range(0, H, 40):
    draw.line([(0, y), (W, y)], fill=(255, 255, 255), width=2)
draw.rectangle([200, 160, 440, 320], outline=(0, 0, 0), width=6)
img.save(sys.argv[1], "JPEG", quality=80, optimize=True)
```

The worker checks every photo with `HEAD` (≤ 1 MiB, `image/jpeg`), so the fixture must stay a real
JPEG under 1 MiB. Never replace it with a real photo.
