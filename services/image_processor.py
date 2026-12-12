import io
from PIL import Image, ImageDraw, ImageFont

def add_watermark(image_bytes: bytes, watermark_text: str) -> bytes:
    """واترمارک را روی عکس می‌زند و بایت‌های خروجی را برمی‌گرداند."""
    img = Image.open(io.BytesIO(image_bytes)).convert("RGBA")

    txt_layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(txt_layer)

    font_size = max(16, int(min(img.width, img.height) * 0.04))
    try:
        font = ImageFont.truetype("arial.ttf", font_size)
    except OSError:
        try:
            font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", font_size)
        except OSError:
            font = ImageFont.load_default()

    # موقعیت: گوشه پایین راست
    bbox = draw.textbbox((0, 0), watermark_text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    x = img.width - tw - 20
    y = img.height - th - 20

    # سایه برای خوانایی
    draw.text((x + 2, y + 2), watermark_text, fill=(0, 0, 0, 160), font=font)
    draw.text((x, y), watermark_text, fill=(255, 255, 255, 220), font=font)

    result = Image.alpha_composite(img, txt_layer).convert("RGB")
    buf = io.BytesIO()
    result.save(buf, format="JPEG", quality=95)
    buf.seek(0)
    return buf.getvalue()