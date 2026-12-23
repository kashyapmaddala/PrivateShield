"""End-to-end: generate real PDFs and check outputs and labels."""
import json
import random

from faker import Faker

from privateshield.synth import generate as g

EXPECTED_FILES = {
    "company_cap_table.pdf", "stock_transfer_agreement.pdf", "spv_agreement.pdf",
    "fund_admin_letter.pdf", "company_confirmation.pdf", "truth.json",
}


def run(tmp_path, n, rate, seed):
    Faker.seed(seed)
    rng = random.Random(seed)
    return [g.generate_one(i, tmp_path, rng, rate) for i in range(n)]


def test_creates_all_files_and_valid_pdfs(tmp_path):
    run(tmp_path, 3, 0.5, 1)
    for d in tmp_path.glob("deal_*"):
        assert {p.name for p in d.iterdir()} == EXPECTED_FILES
        for pdf in d.glob("*.pdf"):
            assert pdf.read_bytes().startswith(b"%PDF")
        json.loads((d / "truth.json").read_text())


def test_zero_defect_rate_gives_clean_deals(tmp_path):
    truths = run(tmp_path, 10, 0.0, 2)
    assert all(t["is_clean"] and t["defects"] == [] for t in truths)


def test_full_defect_rate_gives_labeled_defects(tmp_path):
    truths = run(tmp_path, 10, 1.0, 3)
    for t in truths:
        assert 1 <= len(t["defects"]) <= 2
        assert set(t["defects"]) <= set(g.DEFECTS)


def test_same_seed_gives_same_labels(tmp_path):
    a = run(tmp_path / "a", 5, 0.7, 42)
    b = run(tmp_path / "b", 5, 0.7, 42)
    # PDF bytes embed timestamps, so compare labels and facts, not file hashes
    assert [(t["defects"], t["facts"]) for t in a] == [(t["defects"], t["facts"]) for t in b]


def test_hashes_match_files(tmp_path):
    t = run(tmp_path, 1, 0.5, 5)[0]
    d = tmp_path / t["deal_id"]
    for name, h in t["hashes"].items():
        assert g.sha256(d / name) == h