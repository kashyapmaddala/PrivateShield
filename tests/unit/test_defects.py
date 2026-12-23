"""Each defect function should make the scenario's documents disagree in the intended way."""
import random

import pytest
from faker import Faker

from privateshield.synth import generate as g


@pytest.fixture
def scenario():
    Faker.seed(7)
    return g.make_scenario(random.Random(7))


def apply(name, s):
    g.DEFECTS[name](s, random.Random(1))
    return s


def test_base_scenario_is_consistent(scenario):
    s = scenario
    assert s["transfer_shares"] <= s["seller_shares"]
    assert s["total_price"] == pytest.approx(s["transfer_shares"] * s["price"], abs=0.01)
    assert s["spv_shares_stated"] == s["transfer_shares"]
    assert s["spv_class_stated"] == s["class"]
    assert s["term_sheet_mgmt_fee"] == s["mgmt_fee"]
    assert s["rofr_waived"] is True
    assert any(h["name"] == s["seller"] for h in s["holders"])


def test_seller_not_on_register(scenario):
    s = apply("SELLER_NOT_ON_REGISTER", scenario)
    assert all(h["name"] != s["seller"] for h in s["holders"])


def test_double_sold_leaves_seller_short(scenario):
    s = apply("DOUBLE_SOLD_SHARES", scenario)
    held = next(h["shares"] for h in s["holders"] if h["name"] == s["seller"])
    assert held < s["transfer_shares"]
    assert s["prior_transfer"] is not None


def test_share_count_mismatch(scenario):
    s = apply("SHARE_COUNT_MISMATCH", scenario)
    assert s["spv_shares_stated"] != s["transfer_shares"]


def test_class_mismatch(scenario):
    s = apply("SHARE_CLASS_MISMATCH", scenario)
    assert s["spv_class_stated"] != s["class"]


def test_price_math_error(scenario):
    s = apply("PRICE_MATH_ERROR", scenario)
    assert s["transfer_agreement_price_total"] != pytest.approx(s["total_price"], abs=0.01)


def test_rofr_not_waived(scenario):
    assert apply("ROFR_NOT_WAIVED", scenario)["rofr_waived"] is False


def test_unauthorized_signatory(scenario):
    s = apply("UNAUTHORIZED_SIGNATORY", scenario)
    assert s["confirm_signer"]["name"] not in {o["name"] for o in s["officers"]}


def test_fee_mismatch(scenario):
    s = apply("FEE_MISMATCH", scenario)
    assert s["term_sheet_mgmt_fee"] != s["mgmt_fee"]


def test_wire_mismatch(scenario):
    s = apply("WIRE_MISMATCH", scenario)
    assert s["spv_wire_account"] != s["wire_account"]


def test_cap_total_mismatch(scenario):
    s = apply("CAP_TABLE_TOTAL_MISMATCH", scenario)
    assert s["cap_table_total_override"] != sum(h["shares"] for h in s["holders"])


def test_every_defect_has_a_test():
    """Fails if someone adds a defect to DEFECTS without adding a test here."""
    import inspect
    import sys
    src = inspect.getsource(sys.modules[__name__])
    for name in g.DEFECTS:
        assert f'"{name}"' in src, f"No test for defect {name}"