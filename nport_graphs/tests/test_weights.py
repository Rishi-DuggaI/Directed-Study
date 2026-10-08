"""Sharpe calculation, scaling, month mapping, class choice and name matching on tiny hand-made data."""

import math

import pandas as pd
import pytest

from common import nport_weights as nw


def test_sharpe_by_hand():
    # returns 1%, 2%, 3%: mean 0.02, std (ddof=1) 0.01 -> sqrt(12) * 2 = 6.9282
    assert nw.sharpe_raw([0.01, 0.02, 0.03]) == pytest.approx(math.sqrt(12) * 2)
    # 12% annual risk-free = 1% a month: excess 0, 1%, 2% -> mean 0.01, std 0.01 -> sqrt(12) = 3.4641
    assert nw.sharpe_raw([0.01, 0.02, 0.03], risk_free_annual=0.12) == pytest.approx(math.sqrt(12))
    assert nw.sharpe_raw([0.01, 0.01, 0.01]) is None      # std = 0 -> insufficient data


def test_scale_weights():
    w = nw.scale_weights({"lo": -1.0, "mid": 0.0, "hi": 1.0, "none": None})
    assert w == pytest.approx({"lo": 0.01, "mid": 0.505, "hi": 1.0, "none": 0.01})
    assert all(v > 0 for v in w.values())


def test_normalize_name():
    assert nw.normalize_name("State Street(R)  SPDR(R) S&P 500 ETF") == "state street r spdr r s p 500 etf"


def write_quarter(folder, filings):
    """filings: (accession, series_id, name, class_id, report_date, filing_date, sub_type, r1, r2, r3)"""
    folder.mkdir(parents=True)
    cols = lambda *c: "\t".join(c) + "\n"
    (folder / "SUBMISSION.tsv").write_text(cols("ACCESSION_NUMBER", "SUB_TYPE", "REPORT_DATE", "FILING_DATE")
                                           + "".join(cols(f[0], f[6], f[4], f[5]) for f in filings))
    (folder / "FUND_REPORTED_INFO.tsv").write_text(cols("ACCESSION_NUMBER", "SERIES_ID", "SERIES_NAME")
                                                   + "".join(cols(f[0], f[1], f[2]) for f in filings))
    (folder / "MONTHLY_TOTAL_RETURN.tsv").write_text(
        cols("ACCESSION_NUMBER", "CLASS_ID", "MONTHLY_TOTAL_RETURN1", "MONTHLY_TOTAL_RETURN2", "MONTHLY_TOTAL_RETURN3")
        + "".join(cols(f[0], f[3], *map(str, f[7:])) for f in filings))


def test_months_mapping_and_amendment(tmp_path):
    write_quarter(tmp_path / "2026q2_nport", [
        ("acc1", "S1", "Alpha ETF", "C1", "31-MAR-2026", "29-MAY-2026", "NPORT-P", 1.0, 2.0, 3.0),
        ("acc2", "S1", "Alpha ETF", "C1", "31-MAR-2026", "15-JUN-2026", "NPORT-P/A", 1.0, 2.0, 4.0),  # amendment
    ])
    write_quarter(tmp_path / "2026q1_nport", [
        ("acc0", "S1", "Alpha ETF", "C1", "31-DEC-2025", "28-FEB-2026", "NPORT-P", -1.0, 0.5, 0.0),
    ])
    returns, series = nw.load_nport_history(tmp_path)
    got = returns.sort_values("MONTH").set_index(returns.sort_values("MONTH")["MONTH"].astype(str))["RET"]
    # Dec-2025 filing covers Oct, Nov, Dec; Mar-2026 covers Jan, Feb, Mar; percent -> decimal; amendment wins for Mar
    assert got.to_dict() == pytest.approx({"2025-10": -0.01, "2025-11": 0.005, "2025-12": 0.0,
                                           "2026-01": 0.01, "2026-02": 0.02, "2026-03": 0.04})
    assert set(series["NAME_KEY"]) == {"alpha etf"}


def test_choose_classes():
    months = lambda sid, cid, n: [{"SERIES_ID": sid, "CLASS_ID": cid, "MONTH": i, "RET": 0.0} for i in range(n)]
    returns = pd.DataFrame(months("S1", "C_ETF", 20) + months("S1", "C_MF", 30)        # ETF class wins despite fewer months
                           + months("S2", "C_B", 30) + months("S2", "C_A", 30)         # tie on months -> C_A
                           + months("S3", "C_X", 10) + months("S3", "C_Y", 25))        # most months -> C_Y
    got = nw.choose_classes(returns, {"S1", "S2", "S3"}, {"C_ETF": "ETFX"}).set_index("SERIES_ID")["CLASS_ID"]
    assert got.to_dict() == {"S1": "C_ETF", "S2": "C_A", "S3": "C_Y"}


def test_match_nodes():
    series = pd.DataFrame({"SERIES_ID": ["S1", "S2", "S3"], "SERIES_NAME": ["Alpha ETF", "Growth Fund", "GROWTH FUND"]})
    series["NAME_KEY"] = series["SERIES_NAME"].map(nw.normalize_name)
    nodes = pd.DataFrame({"node_id": ["ALP", "GRO", "GR2", "ZZZ"],
                          "name": ["alpha  etf", "Growth Fund", "Growth Fund", "Unknown ETF"],
                          "series_id": [None, "S3", None, None]})
    m = nw.match_nodes(nodes, series).set_index("node")["series_id"]
    assert m["ALP"] == "S1"                 # unique normalized name
    assert m["GRO"] == "S3"                 # two series share the name; the node's series_id picks one
    assert pd.isna(m["GR2"]) and pd.isna(m["ZZZ"])   # ambiguous / no match -> unmatched, never guessed
