"""
PrivateShield synthetic document generator.

Creates, per scenario, a set of PDFs that a verifier would see for one SPV purchase:
  1. company_cap_table.pdf        - company's share ledger + authorized signatories
  2. stock_transfer_agreement.pdf - seller -> SPV transfer
  3. spv_agreement.pdf            - SPV term sheet + operating terms (fees, wire)
  4. fund_admin_letter.pdf        - administrator's expected wire + fee schedule
  5. company_confirmation.pdf     - company approval + ROFR waiver
plus truth.json: the structured ground truth AND the list of injected defects.

All company/person names are fictional. Do not use real company names.

Usage:
    pip install reportlab faker
    python generate.py --n 50 --defect-rate 0.6 --seed 42 --out out
    python generate.py --n 5 --llm        # optional: paraphrase boilerplate via local Ollama
"""
import argparse
import hashlib
import json
import random
import urllib.request
from datetime import date, timedelta
from pathlib import Path

from faker import Faker
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

fake = Faker("en_US")

# --------------------------------------------------------------------------- #
# Optional LLM paraphrasing (boilerplate ONLY - never numbers, names, dates)
# --------------------------------------------------------------------------- #
USE_LLM = False


def llm_rewrite(text: str, model: str = "llama3.2") -> str:
    """Paraphrase legal boilerplate with a local Ollama model. Falls back to original text."""
    if not USE_LLM:
        return text
    prompt = (
        "Rewrite this legal clause in different wording, keeping the exact meaning. "
        "Do not change any names, numbers, dates or defined terms. Return only the clause.\n\n" + text
    )
    try:
        req = urllib.request.Request(
            "http://localhost:11434/api/generate",
            data=json.dumps({"model": model, "prompt": prompt, "stream": False}).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=60) as r:
            out = json.loads(r.read())["response"].strip()
        return out or text
    except Exception:
        return text


# --------------------------------------------------------------------------- #
# Scenario (ground truth)
# --------------------------------------------------------------------------- #
CLASSES = ["Common", "Series A Preferred", "Series B Preferred", "Series C Preferred"]
SUFFIX = ["Technologies", "Dynamics", "Labs", "Aerospace", "Systems", "Robotics", "Bio", "Holdings"]
PREFIX = ["Northwind", "Helio", "Vantor", "Orbitra", "Kestrel", "Lumina", "Quanta", "Aether", "Brightwell"]


def money(x):
    return f"${x:,.2f}"


def make_scenario(rng: random.Random) -> dict:
    company = f"{rng.choice(PREFIX)} {rng.choice(SUFFIX)}, Inc."
    state = rng.choice(["Delaware", "Delaware", "Delaware", "Nevada"])
    share_class = rng.choice(CLASSES[1:])
    price = round(rng.uniform(8, 220), 2)

    seller = fake.name() if rng.random() < 0.6 else f"{fake.last_name()} Family Trust"
    seller_shares = rng.randrange(50_000, 400_000, 1000)
    transfer_shares = rng.randrange(10_000, seller_shares + 1, 1000)

    # Other holders on the register
    holders = [{"name": seller, "class": share_class, "shares": seller_shares}]
    for _ in range(rng.randint(6, 12)):
        holders.append({
            "name": fake.name() if rng.random() < 0.6 else f"{fake.company()} Ventures LP",
            "class": rng.choice(CLASSES),
            "shares": rng.randrange(5_000, 900_000, 500),
        })
    rng.shuffle(holders)

    officers = [
        {"name": fake.name(), "title": "Chief Executive Officer"},
        {"name": fake.name(), "title": "Chief Financial Officer"},
        {"name": fake.name(), "title": "General Counsel"},
    ]
    signing_officer = rng.choice(officers)

    spv_name = f"{rng.choice(['Apex', 'Summit', 'Meridian', 'Cobalt', 'Harbor'])} " \
               f"{rng.choice(PREFIX)} Access {rng.choice(['I', 'II', 'III'])} LLC"
    total = round(transfer_shares * price, 2)
    mgmt_fee = rng.choice([0.0, 1.0, 1.5, 2.0])
    carry = rng.choice([0, 10, 15, 20])
    setup_fee = rng.choice([0.0, 1.0, 2.0])

    d = date(2025, 1, 1) + timedelta(days=rng.randint(0, 600))
    return {
        "company": company, "state": state, "class": share_class, "price": price,
        "seller": seller, "seller_shares": seller_shares,
        "transfer_shares": transfer_shares, "total_price": total,
        "holders": holders, "officers": officers, "signing_officer": signing_officer,
        "spv_name": spv_name, "sponsor": f"{fake.last_name()} Capital Partners LLC",
        "administrator": f"{rng.choice(['Alder', 'Granite', 'Beacon'])} Fund Services LLC",
        "mgmt_fee": mgmt_fee, "carry": carry, "setup_fee": setup_fee,
        "wire_bank": rng.choice(["First Meridian Bank", "Coastal Trust Bank", "Union Atlantic Bank"]),
        "wire_routing": str(rng.randint(10**8, 10**9 - 1)),
        "wire_account": str(rng.randint(10**9, 10**10 - 1)),
        "transfer_date": d, "confirm_date": d + timedelta(days=rng.randint(2, 20)),
        "rofr_waived": True,
        "transfer_agreement_price_total": total,
        "cap_table_total_override": None,
        "prior_transfer": None,
        "seller_on_register": True,
        "spv_shares_stated": transfer_shares,
        "spv_class_stated": share_class,
        "term_sheet_mgmt_fee": mgmt_fee,
        "spv_wire_account": None,   # set below; defect may change it
        "confirm_signer": signing_officer,
    }


# --------------------------------------------------------------------------- #
# Defect injection: each function mutates the scenario's *document-level* fields
# --------------------------------------------------------------------------- #
def d_seller_not_on_register(s, rng):
    s["holders"] = [h for h in s["holders"] if h["name"] != s["seller"]]
    s["seller_on_register"] = False


def d_double_sold(s, rng):
    keep = s["transfer_shares"] // rng.choice([2, 3])
    other = f"{fake.company()} Access Fund LLC"
    for h in s["holders"]:
        if h["name"] == s["seller"]:
            h["shares"] = max(keep, 1000)
    s["prior_transfer"] = {
        "to": other, "shares": s["seller_shares"] - max(keep, 1000),
        "date": s["transfer_date"] - timedelta(days=rng.randint(20, 200)),
    }


def d_share_count_mismatch(s, rng):
    s["spv_shares_stated"] = s["transfer_shares"] + rng.choice([-5000, -1000, 1000, 2500, 10000])


def d_class_mismatch(s, rng):
    s["spv_class_stated"] = rng.choice([c for c in CLASSES if c != s["class"]])


def d_price_math_error(s, rng):
    s["transfer_agreement_price_total"] = round(s["total_price"] * rng.choice([0.9, 1.05, 1.1]), 2)


def d_rofr_not_waived(s, rng):
    s["rofr_waived"] = False


def d_unauthorized_signatory(s, rng):
    s["confirm_signer"] = {"name": fake.name(), "title": rng.choice(["VP Marketing", "Head of Sales", "Intern"])}


def d_fee_mismatch(s, rng):
    s["term_sheet_mgmt_fee"] = max(0.0, s["mgmt_fee"] - rng.choice([0.5, 1.0, 1.5])) \
        if s["mgmt_fee"] > 0 else rng.choice([0.5, 1.0])


def d_wire_mismatch(s, rng):
    s["spv_wire_account"] = str(rng.randint(10**9, 10**10 - 1))


def d_cap_total_mismatch(s, rng):
    true_total = sum(h["shares"] for h in s["holders"])
    s["cap_table_total_override"] = true_total + rng.choice([-25_000, 12_500, 100_000])


DEFECTS = {
    "SELLER_NOT_ON_REGISTER": d_seller_not_on_register,
    "DOUBLE_SOLD_SHARES": d_double_sold,
    "SHARE_COUNT_MISMATCH": d_share_count_mismatch,
    "SHARE_CLASS_MISMATCH": d_class_mismatch,
    "PRICE_MATH_ERROR": d_price_math_error,
    "ROFR_NOT_WAIVED": d_rofr_not_waived,
    "UNAUTHORIZED_SIGNATORY": d_unauthorized_signatory,
    "FEE_MISMATCH": d_fee_mismatch,
    "WIRE_MISMATCH": d_wire_mismatch,
    "CAP_TABLE_TOTAL_MISMATCH": d_cap_total_mismatch,
}


# --------------------------------------------------------------------------- #
# PDF rendering
# --------------------------------------------------------------------------- #
def styles_for(font_family: str):
    base = getSampleStyleSheet()
    bold = {"Helvetica": "Helvetica-Bold", "Times-Roman": "Times-Bold"}[font_family]
    return {
        "title": ParagraphStyle("t", parent=base["Title"], fontName=bold, fontSize=16, spaceAfter=10),
        "h": ParagraphStyle("h", parent=base["Heading2"], fontName=bold, fontSize=11, spaceBefore=10),
        "p": ParagraphStyle("p", parent=base["Normal"], fontName=font_family, fontSize=10, leading=14,
                            spaceAfter=6),
        "small": ParagraphStyle("s", parent=base["Normal"], fontName=font_family, fontSize=8, textColor=colors.grey),
    }


def table(data, col_widths=None, header=True):
    t = Table(data, colWidths=col_widths, repeatRows=1 if header else 0)
    style = [("FONTSIZE", (0, 0), (-1, -1), 9), ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
             ("VALIGN", (0, 0), (-1, -1), "TOP")]
    if header:
        style.append(("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E8E8E8")))
    t.setStyle(TableStyle(style))
    return t


def sig_block(st, name, title, who):
    return [Spacer(1, 18), Paragraph(f"<b>{who}</b>", st["p"]),
            Paragraph(f"By: ______________________ <i>/s/ {name}</i>", st["p"]),
            Paragraph(f"Name: {name}<br/>Title: {title}", st["p"])]


def build(path, story):
    SimpleDocTemplate(str(path), pagesize=letter, leftMargin=inch, rightMargin=inch,
                      topMargin=inch, bottomMargin=inch).build(story)


def doc_cap_table(path, s, st):
    holders = sorted(s["holders"], key=lambda h: -h["shares"])
    total = sum(h["shares"] for h in holders)
    shown = s["cap_table_total_override"] or total
    story = [Paragraph(f"{s['company']}", st["title"]),
             Paragraph(f"Stock Ledger / Capitalization Summary as of "
                       f"{(s['transfer_date'] - timedelta(days=3)).strftime('%B %d, %Y')}", st["p"]),
             Paragraph(f"State of incorporation: {s['state']}", st["p"]), Spacer(1, 8)]
    rows = [["Holder of Record", "Class", "Shares", "% of Issued"]]
    for h in holders:
        rows.append([h["name"], h["class"], f"{h['shares']:,}", f"{h['shares'] / total * 100:.2f}%"])
    rows.append(["TOTAL ISSUED AND OUTSTANDING", "", f"{shown:,}", ""])
    story.append(table(rows, [2.6 * inch, 1.5 * inch, 1.1 * inch, 1.0 * inch]))

    if s["prior_transfer"]:
        p = s["prior_transfer"]
        story += [Paragraph("Transfer History (recent)", st["h"]),
                  table([["Date", "From", "To", "Shares"],
                         [p["date"].isoformat(), s["seller"], p["to"], f"{p['shares']:,}"]])]
    story += [Paragraph("Authorized Signatories for Stock Transfers", st["h"]),
              table([["Name", "Title"]] + [[o["name"], o["title"]] for o in s["officers"]])]
    story.append(Paragraph("This summary is provided for informational purposes and is subject to the "
                           "Company's Bylaws and Right of First Refusal and Co-Sale Agreement.", st["small"]))
    build(path, story)


def doc_transfer(path, s, st):
    clause = llm_rewrite(
        "Seller represents and warrants that it is the sole legal and beneficial owner of the Shares, free "
        "of all liens and encumbrances, and has full power and authority to transfer the Shares, subject to "
        "the Company's Right of First Refusal and any transfer restrictions in the Company's governing "
        "documents.")
    story = [Paragraph("STOCK TRANSFER AGREEMENT", st["title"]),
             Paragraph(f"This Stock Transfer Agreement is made on {s['transfer_date'].strftime('%B %d, %Y')} "
                       f"between <b>{s['seller']}</b> (\"Seller\") and <b>{s['spv_name']}</b> (\"Buyer\"), "
                       f"with respect to shares of <b>{s['company']}</b> (the \"Company\").", st["p"]),
             Paragraph("1. Shares and Price", st["h"]),
             table([["Class", "Shares", "Price / Share", "Aggregate Price"],
                    [s["class"], f"{s['transfer_shares']:,}", money(s["price"]),
                     money(s["transfer_agreement_price_total"])]]),
             Paragraph("2. Representations of Seller", st["h"]), Paragraph(clause, st["p"]),
             Paragraph("3. Company Approval", st["h"]),
             Paragraph("Closing is conditioned on (a) the Company's written consent to the transfer and "
                       "(b) expiry or waiver of the Right of First Refusal.", st["p"])]
    story += sig_block(st, s["seller"].replace(" Family Trust", ""), "Seller / Trustee", "SELLER")
    story += sig_block(st, fake.name(), "Manager", f"BUYER: {s['spv_name']}")
    build(path, story)


def doc_spv(path, s, st):
    wire_acct = s["spv_wire_account"] or s["wire_account"]
    intro = llm_rewrite(
        "The Company is a special purpose vehicle formed solely to acquire, hold and dispose of the "
        "Portfolio Shares for the benefit of its Members, and shall not engage in any other business.")
    story = [Paragraph(f"{s['spv_name']}", st["title"]),
             Paragraph("Summary of Terms and Limited Liability Company Agreement (Excerpt)", st["p"]),
             Paragraph("Term Sheet", st["h"]),
             table([["Sponsor", s["sponsor"]], ["Underlying Company", s["company"]],
                    ["Security", f"{s['spv_class_stated']} Stock"],
                    ["Shares Acquired", f"{s['spv_shares_stated']:,}"],
                    ["Purchase Price / Share", money(s["price"])],
                    ["Management Fee (annual)", f"{s['term_sheet_mgmt_fee']:.1f}%"],
                    ["Carried Interest", f"{s['carry']}%"],
                    ["Administrator", s["administrator"]]], [2.2 * inch, 4 * inch], header=False),
             Paragraph("Section 2. Purpose", st["h"]), Paragraph(intro, st["p"]),
             Paragraph("Section 5. Fees and Expenses", st["h"]),
             Paragraph(f"The Sponsor shall receive an annual management fee equal to <b>{s['mgmt_fee']:.1f}%</b> "
                       f"of committed capital, a one-time organizational fee of <b>{s['setup_fee']:.1f}%</b>, "
                       f"and carried interest of <b>{s['carry']}%</b> of net profits.", st["p"]),
             Paragraph("Section 7. Subscription Payments", st["h"]),
             Paragraph("Members shall remit subscription funds by wire only to the account below:", st["p"]),
             table([["Bank", s["wire_bank"]], ["ABA Routing", s["wire_routing"]],
                    ["Account No.", wire_acct], ["Beneficiary", s["spv_name"]]],
                   [2.2 * inch, 4 * inch], header=False)]
    story += sig_block(st, s["sponsor"].replace(" LLC", ""), "Managing Member", f"{s['spv_name']}")
    build(path, story)


def doc_admin(path, s, st):
    story = [Paragraph(s["administrator"], st["title"]),
             Paragraph(f"Administrator Confirmation - {s['spv_name']}", st["p"]),
             Paragraph("We confirm we serve as administrator for the above entity. Investor funds should be "
                       "directed only to the account set out below. We will not change wire instructions "
                       "without call-back verification.", st["p"]),
             table([["Bank", s["wire_bank"]], ["ABA Routing", s["wire_routing"]],
                    ["Account No.", s["wire_account"]], ["Account Name", s["spv_name"]]],
                   [2.2 * inch, 4 * inch], header=False),
             Paragraph("Fee Schedule per Administration Agreement", st["h"]),
             table([["Item", "Rate"], ["Management fee", f"{s['mgmt_fee']:.1f}% p.a."],
                    ["Organizational fee", f"{s['setup_fee']:.1f}%"], ["Carry", f"{s['carry']}%"]])]
    build(path, story)


def doc_confirmation(path, s, st):
    if s["rofr_waived"]:
        rofr = (f"The Company hereby waives its Right of First Refusal and the co-sale rights of other "
                f"stockholders with respect to this transfer, effective {s['confirm_date'].isoformat()}.")
    else:
        rofr = ("The Company's Right of First Refusal period remains open as of the date of this letter. "
                "No waiver has been granted.")
    story = [Paragraph(s["company"], st["title"]),
             Paragraph(f"Date: {s['confirm_date'].strftime('%B %d, %Y')}", st["p"]),
             Paragraph(f"Re: Proposed transfer from {s['seller']} to {s['spv_name']}", st["p"]),
             Paragraph(f"The Company confirms that {s['seller']} is the holder of record of "
                       f"{s['holders_seller_shares']:,} shares of {s['class']}.", st["p"]),
             Paragraph(f"The Company consents to the transfer of {s['transfer_shares']:,} shares of "
                       f"{s['class']} to {s['spv_name']}.", st["p"]),
             Paragraph(rofr, st["p"])]
    story += sig_block(st, s["confirm_signer"]["name"], s["confirm_signer"]["title"], s["company"].upper())
    build(path, story)


# --------------------------------------------------------------------------- #
# Orchestration
# --------------------------------------------------------------------------- #
def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def generate_one(idx: int, out: Path, rng: random.Random, defect_rate: float):
    s = make_scenario(rng)
    chosen = []
    if rng.random() < defect_rate:
        k = 1 if rng.random() < 0.75 else 2
        chosen = rng.sample(list(DEFECTS), k)
    for name in chosen:
        DEFECTS[name](s, rng)

    # what the company says the seller holds (reflects defect effects on the register)
    s["holders_seller_shares"] = next((h["shares"] for h in s["holders"] if h["name"] == s["seller"]),
                                      s["seller_shares"])
    st = styles_for(rng.choice(["Helvetica", "Times-Roman"]))

    d = out / f"deal_{idx:04d}"
    d.mkdir(parents=True, exist_ok=True)
    files = {
        "company_cap_table.pdf": doc_cap_table, "stock_transfer_agreement.pdf": doc_transfer,
        "spv_agreement.pdf": doc_spv, "fund_admin_letter.pdf": doc_admin,
        "company_confirmation.pdf": doc_confirmation,
    }
    for fname, fn in files.items():
        fn(d / fname, s, st)

    truth = {
        "deal_id": f"deal_{idx:04d}", "defects": chosen, "is_clean": not chosen,
        "facts": {k: (v.isoformat() if isinstance(v, date) else v) for k, v in s.items()
                  if k in ("company", "class", "price", "seller", "transfer_shares", "total_price",
                           "spv_name", "mgmt_fee", "carry", "setup_fee", "transfer_date")},
        "hashes": {f: sha256(d / f) for f in files},
    }
    (d / "truth.json").write_text(json.dumps(truth, indent=2))
    return truth


def main():
    global USE_LLM
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=10)
    ap.add_argument("--defect-rate", type=float, default=0.6)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", default="out")
    ap.add_argument("--llm", action="store_true", help="paraphrase boilerplate via local Ollama")
    a = ap.parse_args()
    USE_LLM = a.llm
    rng = random.Random(a.seed)
    Faker.seed(a.seed)
    out = Path(a.out)
    out.mkdir(exist_ok=True)

    with open(out / "manifest.jsonl", "w") as m:
        for i in range(a.n):
            m.write(json.dumps(generate_one(i, out, rng, a.defect_rate)) + "\n")
    print(f"Generated {a.n} deals in {out}/ (labels in manifest.jsonl and each truth.json)")


if __name__ == "__main__":
    main()