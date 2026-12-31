"""Reading PNGs, finding masks and working out crops. No Fusion here."""

import math
import struct
import zlib

MASK_PAD = 0.35                          # room left around the mask, as a share of its size
MIN_CROP = 512                           # the crop around a mask is at least this many pixels
CANVAS_SHARE = 0.95  # an outpaint when this share of the masked pixels is black (the Outpaint Canvas)
CANVAS_BLACK = 6     # "black": red and green at most this (0-255)

# Aspect ratios Gemini makes (label, width / height). A frame within 3% of one has it sent.
ASPECTS = [("1:1", 1.0), ("2:3", 2 / 3), ("3:2", 1.5), ("3:4", 0.75), ("4:3", 4 / 3), ("4:5", 0.8),
           ("5:4", 1.25), ("9:16", 9 / 16), ("16:9", 16 / 9), ("21:9", 21 / 9)]


def nearest_aspect(size, tolerance=0.03):
    """The Gemini aspect ratio label (such as "16:9") that (width, height) is within `tolerance` of, or None."""
    try:
        ratio = size[0] / float(size[1])
    except (TypeError, ZeroDivisionError, IndexError):
        return None
    label, value = min(ASPECTS, key=lambda a: abs(math.log(ratio / a[1])))
    return label if abs(ratio / value - 1) <= tolerance else None


def png_first_channel(data, channel=0):
    """(width, height, rows) for a PNG: rows is one bytearray per row (top first) holding the first
    channel (red, or grey) as 0-255, or the channel given (1 green, 2 blue). Only what Fusion's
    Saver writes (no interlace)."""
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG")
    pos, idat, header = 8, [], None
    while pos + 8 <= len(data):
        length, kind = struct.unpack(">I4s", data[pos:pos + 8])
        chunk = data[pos + 8:pos + 8 + length]
        if kind == b"IHDR":
            header = struct.unpack(">IIBBBBB", chunk)
        elif kind == b"IDAT":
            idat.append(chunk)
        elif kind == b"IEND":
            break
        pos += 12 + length
    if not header:
        raise ValueError("no PNG header")
    width, height, depth, colour, _, _, interlace = header
    channels = {0: 1, 2: 3, 4: 2, 6: 4}.get(colour)
    if channels is None or depth not in (8, 16) or interlace:
        raise ValueError("unsupported PNG (colour type %d, %d bit)" % (colour, depth))
    if channel >= channels:
        raise ValueError("the PNG has no channel %d" % channel)
    bpp = channels * depth // 8
    stride = width * bpp
    raw = zlib.decompress(b"".join(idat))
    rows, prev = [], bytearray(stride)
    for y in range(height):
        start = y * (stride + 1)
        kind = raw[start]
        line = bytearray(raw[start + 1:start + 1 + stride])
        if kind == 1:
            for i in range(bpp, stride):
                line[i] = (line[i] + line[i - bpp]) & 255
        elif kind == 2:
            for i in range(stride):
                line[i] = (line[i] + prev[i]) & 255
        elif kind == 3:
            for i in range(stride):
                left = line[i - bpp] if i >= bpp else 0
                line[i] = (line[i] + ((left + prev[i]) >> 1)) & 255
        elif kind == 4:
            for i in range(stride):
                a = line[i - bpp] if i >= bpp else 0
                b = prev[i]
                c = prev[i - bpp] if i >= bpp else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pred = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                line[i] = (line[i] + pred) & 255
        rows.append(line[channel * depth // 8::bpp])  # the channel's first byte (high byte at 16 bit)
        prev = line
    return width, height, rows


def grey_png(width, height, rows):
    """An 8-bit grey PNG from one bytes object per row, top first."""
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xffffffff)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)) +
            chunk(b"IDAT", zlib.compress(b"".join(b"\0" + bytes(row) for row in rows), 6)) + chunk(b"IEND", b""))


def mask_bounds(width, height, rows, threshold=8):
    """(x0, y0, x1, y1) of the pixels brighter than `threshold` (x1, y1 one past the end, y from the
    top), or None when the mask is empty."""
    x0, y0, x1, y1 = width, height, -1, -1
    for y, row in enumerate(rows):
        lit = [x for x, v in enumerate(row) if v > threshold]
        if lit:
            y0, y1 = min(y0, y), y
            x0, x1 = min(x0, lit[0]), max(x1, lit[-1])
    if x1 < 0:
        return None
    return x0, y0, x1 + 1, y1 + 1


def crop_box(frame_w, frame_h, bounds, pad=MASK_PAD, min_size=MIN_CROP):
    """The area to send around a mask: (x, y, w, h) with y from the top, plus the Gemini aspect
    ratio label it matches (or None when the frame edge got in the way).

    Leaves room around the mask, grows to at least `min_size`, then to the nearest Gemini shape,
    and stays inside the frame."""
    bx0, by0, bx1, by1 = bounds
    bw, bh = max(1, bx1 - bx0), max(1, by1 - by0)
    room = max(48, int(pad * max(bw, bh)))
    w, h = bw + 2 * room, bh + 2 * room
    if max(w, h) < min_size:
        grow = min_size / float(max(w, h))
        w, h = w * grow, h * grow
    label, value = min(ASPECTS, key=lambda a: abs(math.log((w / float(h)) / a[1])))
    if w / float(h) < value:
        w = h * value
    else:
        h = w / value
    w, h = int(round(min(w, frame_w))), int(round(min(h, frame_h)))
    cx, cy = (bx0 + bx1) / 2.0, (by0 + by1) / 2.0
    x = int(round(min(max(cx - w / 2.0, 0), frame_w - w)))
    y = int(round(min(max(cy - h / 2.0, 0), frame_h - h)))
    # The frame edge may have changed the shape: name the Gemini shape it is now, if any.
    exact = [a for a in ASPECTS if abs((w / float(h)) / a[1] - 1) <= 0.01]
    return (x, y, w, h), (exact[0][0] if exact else None)


def png_has_alpha(data):
    """True for a PNG with an alpha channel (colour type 4 or 6), given its first bytes."""
    return len(data) > 25 and data[:8] == b"\x89PNG\r\n\x1a\n" and data[25] in (4, 6)


def file_has_alpha(path):
    try:
        with open(path, "rb") as f:
            return png_has_alpha(f.read(32))
    except OSError:
        return False


def image_size(data):
    """(width, height) of a PNG or JPEG held in `data`, or None."""
    try:
        if data[:8] == b"\x89PNG\r\n\x1a\n":
            return struct.unpack(">II", data[16:24])
        if data[:2] == b"\xff\xd8":
            pos = 2
            while pos + 9 < len(data):
                if data[pos] != 0xFF:
                    pos += 1
                    continue
                marker = data[pos + 1]
                if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
                    pos += 2
                    continue
                length = struct.unpack(">H", data[pos + 2:pos + 4])[0]
                if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                    h, w = struct.unpack(">HH", data[pos + 5:pos + 9])
                    return w, h
                pos += 2 + length
    except Exception:
        pass
    return None


def masked_area_is_black(alpha_rows, red_rows, green_rows):
    """True when nearly all the pixels inside the mask are black, as the Outpaint Canvas leaves the
    area to fill: then the fill is an outpaint, not a removal."""
    inside = black = 0
    for arow, rrow, grow in zip(alpha_rows, red_rows, green_rows):
        for a, r, g in zip(arow, rrow, grow):
            if a >= 128:
                inside += 1
                if r <= CANVAS_BLACK and g <= CANVAS_BLACK:
                    black += 1
    return inside > 0 and black >= CANVAS_SHARE * inside


SOLID_LEVEL = 247                        # an alpha this bright everywhere means "no mask"


def alpha_rows_kind(width, height, rows):
    """"solid" (no mask: the alpha is white everywhere), "empty" (black everywhere) or "mask"."""
    low, high = 255, 0
    for row in rows:
        if row:
            low, high = min(low, min(row)), max(high, max(row))
    if low >= SOLID_LEVEL:
        return "solid"
    if high <= 8:
        return "empty"
    return "mask"
