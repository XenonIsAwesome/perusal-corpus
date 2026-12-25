"""Deterministic file contents: pictures, binaries and very large files."""

import hashlib
import struct
import zlib


def noise(seed, size):
    """`size` pseudo-random bytes that depend only on `seed`."""
    out = bytearray()
    counter = 0
    while len(out) < size:
        out += hashlib.sha256(f"{seed}:{counter}".encode()).digest()
        counter += 1
    return bytes(out[:size])


def stored_zlib(data):
    """A zlib stream of stored blocks. zlib.compress output differs between zlib builds; this does not."""
    out = bytearray(b"\x78\x01")
    for start in range(0, len(data) or 1, 65535):
        block = data[start:start + 65535]
        last = start + 65535 >= len(data)
        out += struct.pack("<BHH", int(last), len(block), len(block) ^ 0xFFFF) + block
    out += struct.pack(">I", zlib.adler32(data))
    return bytes(out)


def png(width, height, pixel):
    """An RGB PNG; `pixel(x, y)` gives (r, g, b)."""

    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))

    raw = bytearray()
    for y in range(height):
        raw.append(0)
        for x in range(width):
            raw += bytes(pixel(x, y))
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", stored_zlib(bytes(raw))) + chunk(b"IEND", b"")


def bmp(width, height, pixel):
    row = (width * 3 + 3) // 4 * 4
    head = b"BM" + struct.pack("<IHHI", 54 + row * height, 0, 0, 54)
    head += struct.pack("<IiiHHIIiiII", 40, width, height, 1, 24, 0, row * height, 2835, 2835, 0, 0)
    body = bytearray()
    for y in reversed(range(height)):
        line = bytearray()
        for x in range(width):
            r, g, b = pixel(x, y)
            line += bytes((b, g, r))
        body += line + bytes(row - len(line))
    return head + bytes(body)


def disc(width, height, ink, paper=(253, 252, 248), radius=0.35):
    """A pixel function: a filled circle on a plain background."""
    r = min(width, height) * radius

    def pixel(x, y):
        inside = (x - width / 2) ** 2 + (y - height / 2) ** 2 <= r * r
        return ink if inside else paper

    return pixel


def svg(fill, label):
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="200" height="80" viewBox="0 0 200 80">\n'
        f'  <rect width="200" height="80" rx="10" fill="{fill}"/>\n'
        f'  <text x="100" y="48" font-size="24" text-anchor="middle" fill="#ffffff">{label}</text>\n'
        "</svg>\n"
    )
