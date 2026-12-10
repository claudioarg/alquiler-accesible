"""Checks on the real downloaded data (skipped if data/ is empty)."""
import pytest

from alquiler import data

pytestmark = pytest.mark.skipif(not (data.DATA / data.FILES["rent"]).exists(),
                                reason="run python run.py first to download the data")


def test_real_rent_table_matches_report_headline():
    rents = data.load_rents()
    # Values printed in the report's text summary (IDECBA informe 2071, page 2).
    assert rents.loc["City total"].tolist() == [587_215, 800_094, 1_248_298]
    assert rents.drop(index="City total")["2 rooms"].notna().all()


def test_real_eph_is_caba_second_quarter():
    hh, ind = data.load_eph()
    assert set(hh["AGLOMERADO"]) == {32}
    assert len(hh) > 300 and (hh["II7"] == 3).sum() > 100
    assert (ind["ESTADO"] == 1).all()


def test_real_cpi_covers_both_quarters():
    cpi = data.load_cpi()
    assert str(cpi.index.min()) <= "2026-04" and str(cpi.index.max()) >= "2026-09"
