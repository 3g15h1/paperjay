"""A medical bill's amount due is the patient's share (0.8.4): when the page lists the gross charge
with the insurance payment and the adjustments below it, the total is what is left after them."""
from datetime import date

from paperjay import ask, profile
from paperjay.reminders import upcoming
from paperjay.textutil import patient_share

LAB_BILL = """Example Labs
Invoice number: 1048576-7
Patient invoice for lab services on 09/15/2026 -
Due date: 12/18/2026
$4,200.00
Insurance paid:
-$830.40
Adjustments:
-$3,100.25
Per your insurance, the amount due reflects the payments and discounts shown above.
"""


def test_gross_minus_insurance_and_adjustments():
    # "the amount due reflects ..." names no amount, so it doesn't say the total is owed
    assert patient_share(LAB_BILL, 4200.00) == 269.35


def test_amount_on_the_same_line_as_its_label():
    text = ("Example Labs\nTotal charges $4,200.00\nInsurance payments: ($830.40)\n"
            "Contractual adjustment -$3,100.25\n")
    assert patient_share(text, 4200.00) == 269.35


def test_amount_on_the_next_line_and_several_lines_summed():
    text = "Paid by insurance\n$500.00\nPlan paid:\n-$330.40\nWrite-off\n(3,100.25)\n"
    assert patient_share(text, 4200.00) == 269.35


def test_no_insurance_or_adjustment_lines():
    assert patient_share("Example Labs\nDue date: 12/18/2026\n$4,200.00\n", 4200.00) is None
    assert patient_share("Insurance paid:\nsee the attached statement\n", 4200.00) is None


def test_text_stating_the_total_is_owed():
    text = LAB_BILL + "Amount due $4,200.00\n"
    assert patient_share(text, 4200.00) is None
    text = LAB_BILL.replace("Per your insurance", "Balance due:\n$4,200.00\nPer your insurance")
    assert patient_share(text, 4200.00) is None


def test_payments_that_reach_the_total():
    text = "Insurance paid: -$830.40\nAdjustments: -$3,369.60\n"
    assert patient_share(text, 4200.00) is None  # nothing left
    text = "Insurance paid: -$2,000.00\nAdjustments: -$3,100.25\n"
    assert patient_share(text, 4200.00) is None  # more than the total
    assert patient_share(LAB_BILL, None) is None


def _cards(total=4200.00):
    return {"ai": {"kind": "bill", "category": "medical", "vendor": "Example Labs",
                   "title": "Example Labs invoice", "summary": "Lab services invoice.", "total": total,
                   "dates": [{"label": "due", "date": "2026-12-18"}],
                   "ids": [{"label": "invoice", "value": "1048576-7"}], "tags": [], "dropped": []}}


def test_merge_uses_the_patient_share():
    p = profile.merge(_cards(), content=LAB_BILL)
    assert p["total"] == 269.35
    assert p["src"]["total"] == "ai" and p["conf"]["total"] == 0.8
    assert "minus insurance paid and adjustments" in p["why"]["total"]
    # without the text (or with a person's own total) the total is left alone
    assert profile.merge(_cards())["total"] == 4200.00
    assert profile.merge(_cards(), person={"total": 4200.00}, content=LAB_BILL)["total"] == 4200.00


def test_coming_up_and_ask_show_the_patient_share(lib, con):
    doc_id = lib.add(title="scan", checksum="e" * 64, original_name="scan.pdf", original_ext=".pdf",
                     mime_type="application/pdf", size=10, content=LAB_BILL, status="ready")
    profile.refile(con, doc_id)
    with con:
        profile.save_card(con, doc_id, "ai", LAB_BILL, "fake", 9, _cards()["ai"])
    assert profile.current_profiles(con)[doc_id]["total"] == 269.35
    # the same index and cards the Coming up page and Ask read (ask_api._upcoming)
    idx = ask.Index()
    idx.refresh(con)
    assert idx.cards[doc_id]["total"] == 269.35
    r = upcoming(idx.docs.values(), idx.cards, date(2026, 12, 1), 30)
    [item] = [i for i in r["items"] if i["id"] == doc_id]
    assert (item["label"], item["date"], item["amount"]) == ("due", "2026-12-18", 269.35)
    assert "$269.35 due" in item["text"]
    # Ask's instant answer reads the same merged profile
    asker = ask.Asker(con, index=idx, today=date(2026, 12, 1))
    q = "When is my Example Labs bill due?"
    assert asker.fact_answer(q, asker.retrieve(q)) == \
        "$269.35 is due to Example Labs on December 18, 2026 [1]."


def test_amount_field_fills_with_the_patient_share(lib, con):
    from paperjay import fields
    doc_id = lib.add(title="scan", checksum="f" * 64, original_name="scan.pdf", original_ext=".pdf",
                     mime_type="application/pdf", size=10, content=LAB_BILL, status="ready")
    fields.create(con, "Amount due", "money", "total")
    [f] = fields.for_document(con, doc_id, _cards()["ai"])
    assert (f["value"], f["source"]) == ("269.35", "filled")
