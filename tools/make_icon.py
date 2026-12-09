"""生成应用图标（纯标准库，无需 Pillow）。

输出：
  assets/repomate.png  256x256，用于窗口图标
  assets/repomate.ico  16/24/32/48/64/128/256，用于 exe 图标
"""
from __future__ import annotations

import os
import struct
import zlib

BASE = 1024  # 先按 4 倍绘制，再做盒式降采样，得到平滑边缘
SCALE = 4
SIZES = (256, 128, 64, 48, 32, 24, 16)


def blend(buf, width, x, y, color):
    if x < 0 or y < 0 or x >= width or y >= width:
        return
    index = (y * width + x) * 4
    r, g, b, a = color
    if a >= 255:
        buf[index:index + 4] = bytes((r, g, b, 255))
        return
    alpha = a / 255.0
    inv = 1.0 - alpha
    buf[index] = int(r * alpha + buf[index] * inv)
    buf[index + 1] = int(g * alpha + buf[index + 1] * inv)
    buf[index + 2] = int(b * alpha + buf[index + 2] * inv)
    buf[index + 3] = max(buf[index + 3], a)


def inside_round_rect(x, y, x0, y0, x1, y1, r):
    if x < x0 or x > x1 or y < y0 or y > y1:
        return False
    cx = min(max(x, x0 + r), x1 - r)
    cy = min(max(y, y0 + r), y1 - r)
    return (x - cx) ** 2 + (y - cy) ** 2 <= r * r


def fill_round_rect(buf, width, box, radius, color):
    x0, y0, x1, y1 = box
    for y in range(max(0, int(y0)), min(width, int(y1) + 1)):
        for x in range(max(0, int(x0)), min(width, int(x1) + 1)):
            if inside_round_rect(x, y, x0, y0, x1, y1, radius):
                blend(buf, width, x, y, color)


def thick_line(buf, width, p1, p2, thickness, color):
    x1, y1 = p1
    x2, y2 = p2
    half = thickness / 2.0
    minx, maxx = int(min(x1, x2) - half - 1), int(max(x1, x2) + half + 2)
    miny, maxy = int(min(y1, y2) - half - 1), int(max(y1, y2) + half + 2)
    dx, dy = x2 - x1, y2 - y1
    length_sq = dx * dx + dy * dy or 1
    for y in range(max(0, miny), min(width, maxy)):
        for x in range(max(0, minx), min(width, maxx)):
            t = ((x - x1) * dx + (y - y1) * dy) / length_sq
            t = 0.0 if t < 0 else (1.0 if t > 1 else t)
            px, py = x1 + t * dx, y1 + t * dy
            if (x - px) ** 2 + (y - py) ** 2 <= half * half:
                blend(buf, width, x, y, color)


def circle(buf, width, center, radius, color):
    cx, cy = center
    minx, maxx = int(cx - radius - 1), int(cx + radius + 2)
    miny, maxy = int(cy - radius - 1), int(cy + radius + 2)
    for y in range(max(0, miny), min(width, maxy)):
        for x in range(max(0, minx), min(width, maxx)):
            if (x - cx) ** 2 + (y - cy) ** 2 <= radius * radius:
                blend(buf, width, x, y, color)


def ring(buf, width, center, radius, thickness, color):
    cx, cy = center
    inner = (radius - thickness / 2.0) ** 2
    outer = (radius + thickness / 2.0) ** 2
    minx, maxx = int(cx - radius - thickness), int(cx + radius + thickness)
    miny, maxy = int(cy - radius - thickness), int(cy + radius + thickness)
    for y in range(max(0, miny), min(width, maxy)):
        for x in range(max(0, minx), min(width, maxx)):
            dist = (x - cx) ** 2 + (y - cy) ** 2
            if inner <= dist <= outer:
                blend(buf, width, x, y, color)


def render_master():
    size = BASE
    buf = bytearray(size * size * 4)
    dark = (13, 17, 23, 255)
    green = (63, 185, 80, 255)
    deep_green = (35, 134, 54, 255)
    white = (230, 237, 243, 255)

    # 底板：圆角方块 + 细边框
    fill_round_rect(buf, size, (40, 40, size - 40, size - 40), 190, (48, 54, 61, 255))
    fill_round_rect(buf, size, (52, 52, size - 52, size - 52), 180, dark)

    # 顶部高光条
    fill_round_rect(buf, size, (92, 92, size - 92, 150), 26, (28, 33, 40, 255))

    line_width = 26
    main_x = 350
    branch_x = 660
    top_y = 300
    mid_y = 430
    bottom_y = 770

    # 主线与分支线
    thick_line(buf, size, (main_x, top_y), (main_x, bottom_y), line_width, deep_green)
    thick_line(buf, size, (main_x, mid_y), (branch_x, mid_y), line_width, deep_green)
    thick_line(buf, size, (branch_x, mid_y), (branch_x, bottom_y), line_width, deep_green)

    # 提交节点
    circle(buf, size, (main_x, top_y), 70, green)
    ring(buf, size, (main_x, top_y), 38, 12, dark)
    circle(buf, size, (main_x, mid_y), 52, (56, 139, 253, 255))
    ring(buf, size, (main_x, mid_y), 26, 10, dark)
    circle(buf, size, (branch_x, mid_y), 52, green)
    ring(buf, size, (branch_x, mid_y), 26, 10, dark)
    ring(buf, size, (branch_x, bottom_y), 52, 24, green)
    ring(buf, size, (main_x, bottom_y), 52, 24, green)

    # 右上角上传箭头点缀
    thick_line(buf, size, (770, 330), (770, 190), 18, white)
    thick_line(buf, size, (712, 248), (770, 190), 18, white)
    thick_line(buf, size, (828, 248), (770, 190), 18, white)
    fill_round_rect(buf, size, (706, 340, 834, 360), 10, white)
    return buf, size


def downsample(buf, size, target):
    factor = size / target
    out = bytearray(target * target * 4)
    count = int(factor * factor) or 1
    for y in range(target):
        y0 = int(y * factor)
        y1 = min(size, max(y0 + 1, int((y + 1) * factor)))
        for x in range(target):
            x0 = int(x * factor)
            x1 = min(size, max(x0 + 1, int((x + 1) * factor)))
            r = g = b = a = 0
            total = 0
            for sy in range(y0, y1):
                row = sy * size * 4
                for sx in range(x0, x1):
                    index = row + sx * 4
                    alpha = buf[index + 3]
                    r += buf[index] * alpha
                    g += buf[index + 1] * alpha
                    b += buf[index + 2] * alpha
                    a += alpha
                    total += 1
            index = (y * target + x) * 4
            if a:
                out[index] = int(r / a)
                out[index + 1] = int(g / a)
                out[index + 2] = int(b / a)
                out[index + 3] = int(a / max(1, total))
            else:
                out[index:index + 4] = b"\x00\x00\x00\x00"
    return out


def encode_png(width, height, rgba):
    raw = bytearray()
    stride = width * 4
    for y in range(height):
        raw.append(0)
        raw.extend(rgba[y * stride:(y + 1) * stride])

    def chunk(tag, payload):
        return (struct.pack(">I", len(payload)) + tag + payload +
                struct.pack(">I", zlib.crc32(tag + payload) & 0xFFFFFFFF))

    header = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) +
            chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b""))


def encode_ico(images):
    count = len(images)
    header = struct.pack("<HHH", 0, 1, count)
    entries = b""
    payloads = b""
    offset = 6 + 16 * count
    for size, rgba in images:
        # BMP 结构：BITMAPINFOHEADER + 自下而上的 BGRA + AND 掩码
        pixels = bytearray()
        for y in range(size - 1, -1, -1):
            row = rgba[y * size * 4:(y + 1) * size * 4]
            for x in range(size):
                r, g, b, a = row[x * 4:x * 4 + 4]
                pixels.extend((b, g, r, a))
        mask_stride = ((size + 31) // 32) * 4
        mask = bytes(mask_stride * size)
        info = struct.pack("<IiiHHIIiiII", 40, size, size * 2, 1, 32, 0,
                           len(pixels) + len(mask), 0, 0, 0, 0)
        payload = info + bytes(pixels) + mask
        entries += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32,
                               len(payload), offset)
        offset += len(payload)
        payloads += payload
    return header + entries + payloads


def main():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    assets = os.path.join(root, "assets")
    os.makedirs(assets, exist_ok=True)
    master, size = render_master()
    images = []
    for target in SIZES:
        images.append((target, downsample(master, size, target)))
    png_file = os.path.join(assets, "repomate.png")
    ico_file = os.path.join(assets, "repomate.ico")
    with open(png_file, "wb") as handle:
        handle.write(encode_png(256, 256, images[0][1]))
    with open(ico_file, "wb") as handle:
        handle.write(encode_ico(images))
    print("已生成：")
    print("  " + png_file)
    print("  " + ico_file)


if __name__ == "__main__":
    main()
