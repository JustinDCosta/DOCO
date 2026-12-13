from datetime import date

from doco import db, library, worker
from doco.processing import classify

BILL = """City Power Services Ltd
Electricity bill
Bill date: 04/11/2026
Billing period October
Meter reading 4471
Amount due: Rs. 2,340.00
Due date: 25 November 2026
"""


def test_type_dates_amount_and_sender():
    assert classify.guess_type(BILL) == "bill"
    assert classify.guess_dates(BILL, date(2026, 12, 1)) == ("2026-11-04", "2026-11-25")
    assert classify.guess_amount(BILL) == "Rs. 2,340.00"
    assert classify.guess_correspondent(BILL) == "City Power Services Ltd"


def test_birth_date_is_not_the_document_date():
    text = "PASSPORT\nDate of birth 02/03/2001\nDate of issue 10/01/2020\nDate of expiry 09/01/2030"
    assert classify.guess_dates(text, date(2026, 1, 1)) == ("2020-01-10", "2030-01-09")


def test_unclear_text_stays_unsorted():
    assert classify.guess_type("see you on tuesday") == "other"


def test_worker_files_a_document_and_respects_corrections(admin):
    res = admin.post("/api/documents", files={"files": ("IMG_2041.txt", BILL.encode(), "text/plain")})
    doc_id = res.json()[0]["id"]
    assert worker.run_once()
    doc = admin.get(f"/api/documents/{doc_id}").json()
    assert (doc["status"], doc["doc_type"]) == ("ready", "bill")
    assert doc["title"] == "Bills, City Power Services Ltd"

    admin.patch(f"/api/documents/{doc_id}", json={"doc_type": "property", "title": "Flat electricity"})
    admin.post(f"/api/documents/{doc_id}/reprocess")
    worker.run_once()
    again = admin.get(f"/api/documents/{doc_id}").json()
    assert (again["doc_type"], again["title"]) == ("property", "Flat electricity")

    # The next bill from the same sender follows that correction.
    res = admin.post("/api/documents", files={"files": ("IMG_2042.txt", (BILL + "x").encode(), "text/plain")})
    worker.run_once()
    assert admin.get(f"/api/documents/{res.json()[0]['id']}").json()["doc_type"] == "property"
