"""Genera sidilab.ico (chip con una S) sin dependencias. Uso: python icono.py"""
import struct, zlib

def dentro(x, y, pol):
    c = False
    for i in range(len(pol)):
        (x1, y1), (x2, y2) = pol[i], pol[i - 1]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            c = not c
    return c

def redondo(x, y, x0, y0, x1, y1, r):
    if not (x0 <= x <= x1 and y0 <= y <= y1):
        return False
    cx = min(max(x, x0 + r), x1 - r); cy = min(max(y, y0 + r), y1 - r)
    return (x - cx) ** 2 + (y - cy) ** 2 <= r * r

FONDO, CHIP, PATA, LETRA = (11, 79, 92), (24, 32, 36), (200, 205, 210), (255, 255, 255)
S = [(0.36, 0.33), (0.64, 0.33), (0.64, 0.40), (0.43, 0.40), (0.43, 0.465), (0.64, 0.465), (0.64, 0.67), (0.36, 0.67), (0.36, 0.60), (0.57, 0.60), (0.57, 0.535), (0.36, 0.535)]

def color(u, v):
    if not redondo(u, v, 0, 0, 1, 1, 0.18):
        return None
    if redondo(u, v, 0.24, 0.24, 0.76, 0.76, 0.05):
        return LETRA if dentro(u, v, S) else CHIP
    for k in range(4):
        p = 0.31 + k * 0.127
        for a, b in ((u, v), (v, u)):
            if abs(a - p) < 0.03 and (0.13 < b < 0.24 or 0.76 < b < 0.87):
                return PATA
    return FONDO

def png(n, ss=4):
    filas = []
    for y in range(n):
        f = bytearray([0])
        for x in range(n):
            acc = [0, 0, 0, 0]
            for i in range(ss):
                for j in range(ss):
                    c = color((x + (i + .5) / ss) / n, (y + (j + .5) / ss) / n)
                    if c:
                        acc[0] += c[0]; acc[1] += c[1]; acc[2] += c[2]; acc[3] += 255
            a = acc[3] // (ss * ss)
            f += bytes([acc[0] * 255 // acc[3] if acc[3] else 0, acc[1] * 255 // acc[3] if acc[3] else 0, acc[2] * 255 // acc[3] if acc[3] else 0, a])
        filas.append(bytes(f))
    trozo = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    return b"\x89PNG\r\n\x1a\n" + trozo(b"IHDR", struct.pack(">IIBBBBB", n, n, 8, 6, 0, 0, 0)) + trozo(b"IDAT", zlib.compress(b"".join(filas), 9)) + trozo(b"IEND", b"")

tams = [16, 24, 32, 48, 64, 256]
imgs = [png(n) for n in tams]
cab = struct.pack("<HHH", 0, 1, len(tams))
pos = 6 + 16 * len(tams)
for n, d in zip(tams, imgs):
    cab += struct.pack("<BBBBHHII", n % 256, n % 256, 0, 0, 1, 32, len(d), pos); pos += len(d)
open("sidilab.ico", "wb").write(cab + b"".join(imgs))
open("sidilab.png", "wb").write(imgs[-1])
print("sidilab.ico")
