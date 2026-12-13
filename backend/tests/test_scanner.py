import cv2
import numpy as np

from doco.processing import scanner


def photo_of_a_page(background=(40, 60, 90)):
    """A slightly rotated white sheet on a darker table."""
    img = np.full((1200, 900, 3), background, np.uint8)
    sheet = np.array([[140, 130], [780, 180], [740, 1080], [110, 1030]])
    cv2.fillConvexPoly(img, sheet, (235, 235, 232))
    for y in range(300, 900, 45):
        cv2.line(img, (220, y), (660, y + 25), (30, 30, 30), 6)
    return img, sheet / [900, 1200]


def test_finds_the_corners():
    img, expected = photo_of_a_page()
    corners = scanner.detect(img)
    assert corners is not None
    assert np.abs(np.array(corners) - expected).max() < 0.03


def test_finds_nothing_in_a_blank_wall():
    assert scanner.detect(np.full((800, 600, 3), 128, np.uint8)) is None


def test_flattening_gives_an_upright_page():
    img, _ = photo_of_a_page()
    page = scanner.render(img, scanner.detect(img), "auto", 0)
    assert page.shape[0] > page.shape[1]
    assert np.median(page) > 200


def test_rotation_swaps_sides():
    img, _ = photo_of_a_page()
    assert scanner.render(img, scanner.FULL, "original", 1).shape[:2] == (900, 1200)


def test_scan_flow(admin):
    img, _ = photo_of_a_page()
    res = admin.post("/api/scan/pages", files={"file": ("p.jpg", scanner.encode(img), "image/jpeg")})
    page = res.json()
    assert page["found"]
    body = {"pages": [{"id": page["id"], "corners": page["corners"], "filter": "bw"}], "title": "Gas bill"}
    done = admin.post("/api/scan/finish", json=body)
    assert done.status_code == 201
    doc = admin.get(f"/api/documents/{done.json()['id']}").json()
    assert doc["title"] == "Gas bill" and doc["mime"] == "application/pdf"
