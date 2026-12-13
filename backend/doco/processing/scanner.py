"""Find the sheet of paper in a photo, flatten it and clean it up.

Corners are passed around as fractions of the image size, ordered
top-left, top-right, bottom-right, bottom-left.
"""
import io

import cv2
import numpy as np
from PIL import Image, ImageOps
from pillow_heif import register_heif_opener

register_heif_opener()
Image.MAX_IMAGE_PIXELS = 80_000_000

FULL = [[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]]
FILTERS = ("auto", "original", "grey", "bw")


def load(data: bytes, max_side: int = 2800) -> np.ndarray:
    """Decode any supported photo, upright, as BGR."""
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
    img.thumbnail((max_side, max_side), Image.LANCZOS)
    return cv2.cvtColor(np.asarray(img), cv2.COLOR_RGB2BGR)


def encode(img: np.ndarray, quality: int = 88) -> bytes:
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not ok:
        raise ValueError("Could not encode image")
    return buf.tobytes()


def _order(points: np.ndarray) -> np.ndarray:
    centre = points.mean(axis=0)
    angles = np.arctan2(points[:, 1] - centre[1], points[:, 0] - centre[0])
    ring = points[np.argsort(angles)]  # clockwise on screen
    start = int(np.argmin(ring.sum(axis=1)))
    return np.roll(ring, -start, axis=0)


def _masks(small: np.ndarray):
    """Several views of the photo; paper shows up in at least one of them."""
    grey = cv2.GaussianBlur(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), (5, 5), 0)
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
    for low, high in ((50, 150), (20, 70)):
        edges = cv2.Canny(grey, low, high)
        yield cv2.dilate(cv2.morphologyEx(edges, cv2.MORPH_CLOSE, kernel), kernel)
    _, bright = cv2.threshold(grey, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    yield cv2.morphologyEx(bright, cv2.MORPH_CLOSE, kernel)
    # Paper is usually the least colourful thing on a wooden table.
    saturation = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)[:, :, 1]
    _, pale = cv2.threshold(saturation, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    yield cv2.morphologyEx(pale, cv2.MORPH_CLOSE, kernel)


def detect(img: np.ndarray) -> list[list[float]] | None:
    h, w = img.shape[:2]
    scale = 700 / max(h, w)
    small = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    sh, sw = small.shape[:2]
    # A border lets contours close when the page touches the frame.
    pad = 8
    best, best_score = None, 0.0
    for mask in _masks(small):
        framed = cv2.copyMakeBorder(mask, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=0)
        contours, _ = cv2.findContours(framed, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
        for contour in sorted(contours, key=cv2.contourArea, reverse=True)[:8]:
            hull = cv2.convexHull(contour)
            area = cv2.contourArea(hull)
            share = area / (sw * sh)
            if share < 0.15 or share > 0.98:
                continue
            length = cv2.arcLength(hull, True)
            for eps in (0.02, 0.035, 0.05):
                quad = cv2.approxPolyDP(hull, eps * length, True)
                if len(quad) == 4:
                    break
            if len(quad) != 4:
                continue
            pts = _order(quad.reshape(4, 2).astype(np.float32) - pad)
            squareness = _squareness(pts)
            if squareness < 0.35:
                continue
            fill = cv2.contourArea(contour) / area if area else 0
            score = share * squareness * (0.5 + 0.5 * min(fill, 1))
            if score > best_score:
                best, best_score = pts, score
    if best is None:
        return None
    # Step just inside the edge so no table shows around the page.
    best = best + (best.mean(axis=0) - best) * 0.012
    return [[float(np.clip(x / sw, 0, 1)), float(np.clip(y / sh, 0, 1))] for x, y in best]


def _squareness(pts: np.ndarray) -> float:
    """1.0 for a rectangle, falling towards 0 as corners get sharp or flat."""
    worst = 0.0
    for i in range(4):
        a, b, c = pts[i - 1], pts[i], pts[(i + 1) % 4]
        u, v = a - b, c - b
        cos = abs(float(np.dot(u, v)) / (float(np.linalg.norm(u) * np.linalg.norm(v)) or 1))
        worst = max(worst, cos)
    return 1.0 - worst


def flatten(img: np.ndarray, corners: list[list[float]]) -> np.ndarray:
    h, w = img.shape[:2]
    src = np.array([[x * (w - 1), y * (h - 1)] for x, y in corners], dtype=np.float32)
    tl, tr, br, bl = src
    width = int(max(np.linalg.norm(tr - tl), np.linalg.norm(br - bl))) + 1
    height = int(max(np.linalg.norm(bl - tl), np.linalg.norm(br - tr))) + 1
    if width < 20 or height < 20:
        return img
    dst = np.array([[0, 0], [width - 1, 0], [width - 1, height - 1], [0, height - 1]], dtype=np.float32)
    return cv2.warpPerspective(img, cv2.getPerspectiveTransform(src, dst), (width, height),
                               flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


def _even_light(channel: np.ndarray) -> np.ndarray:
    """Divide out shadows and uneven lighting."""
    h, w = channel.shape
    small = cv2.resize(channel, (max(w // 8, 1), max(h // 8, 1)), interpolation=cv2.INTER_AREA)
    background = cv2.medianBlur(cv2.dilate(small, np.ones((7, 7), np.uint8)), 21)
    background = cv2.resize(background, (w, h), interpolation=cv2.INTER_LINEAR)
    return cv2.divide(channel, background, scale=245)


def enhance(img: np.ndarray, mode: str) -> np.ndarray:
    if mode == "original":
        return img
    if mode == "grey":
        return _even_light(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY))
    if mode == "bw":
        flat = _even_light(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY))
        return cv2.adaptiveThreshold(flat, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 15)
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
    light, a, b = cv2.split(lab)
    return cv2.cvtColor(cv2.merge([_even_light(light), a, b]), cv2.COLOR_LAB2BGR)


def render(img: np.ndarray, corners: list[list[float]], mode: str, turns: int) -> np.ndarray:
    out = enhance(flatten(img, corners), mode)
    turns %= 4
    return np.ascontiguousarray(np.rot90(out, -turns)) if turns else out
