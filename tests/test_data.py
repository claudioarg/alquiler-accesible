import io
import zipfile

import numpy as np
import pandas as pd
import pytest

from alquiler import data

SAMPLE = """C.4 Precio promedio de publicación (pesos) de departamentos en alquiler usados
Comuna 1 ambiente 2 ambientes 3 ambientes
Total 587.215 800.094 1.248.298 C 9
""" + "\n".join(
    f"Comuna {i} 5{i:02d}.000 7{i:02d}.000 1.0{i:02d}.000 extra text" if i != 8
    else "Comuna 8 /// 674.100 887.946 No se calcula" for i in range(1, 16))


def test_parse_rent_text():
    df = data.parse_rent_text(SAMPLE)
    assert df.shape == (16, 3)
    assert df.loc["City total", "2 rooms"] == 800_094
    assert df.loc["City total", "3 rooms"] == 1_248_298
    assert np.isnan(df.loc["Comuna 8", "1 room"])
    assert df.loc["Comuna 8", "2 rooms"] == 674_100
    assert df.loc["Comuna 12", "1 room"] == 512_000


def test_parse_rent_text_ignores_percentage_table():
    # Table C.1 rows ("Comuna 1 100,0 37,7 ...") must not match.
    with pytest.raises(ValueError):
        data.parse_rent_text("Total 587.215 800.094 1.248.298\nComuna 1 100,0 37,7 39,2 18,1")


def test_parse_rent_text_rejects_conflicting_duplicates():
    text = SAMPLE + "\nComuna 6 590.472 784.478 1.230.447 Zamora\nComuna 6 1.000 2.000 3.000"
    with pytest.raises(ValueError):
        data.parse_rent_text(text)


def test_parse_rent_yoy():
    text = ("1 ambiente 587.215 29,2 19.574 32 22 Chacarita 634.805\n"
            "2 ambientes 800.094 29,4 18.607 41 33 Coghlan 594.237\n"
            "3 ambientes 1.248.298 32,9 17.833 63 41 Colegiales 632.749")
    s = data.parse_rent_yoy(text)
    assert s.tolist() == pytest.approx([0.292, 0.294, 0.329])
    with pytest.raises(ValueError):
        data.parse_rent_yoy(text.splitlines()[0])


def test_check_content():
    data.check_content(b"%PDF-1.7 ...", "pdf")
    data.check_content(b"PK\x03\x04", "zip")
    data.check_content(b"a;b\n1;2", "csv")
    for content, kind in [(b"<html>error</html>", "pdf"), (b"<!DOCTYPE html>", "zip"),
                          (b"  <!doctype html><html>", "csv")]:
        with pytest.raises(ValueError):
            data.check_content(content, kind)


def test_download_records_manifest_for_cached_files(tmp_path):
    for name in data.FILES.values():
        (tmp_path / name).write_bytes(b"x")
    m = data.download(data_dir=tmp_path)  # nothing fetched: all files are present
    assert set(m) == set(data.FILES)
    assert m["cpi"]["bytes"] == 1 and len(m["cpi"]["sha256"]) == 64
    assert data.read_manifest(tmp_path) == m


def test_parse_rent_text_needs_total():
    with pytest.raises(ValueError):
        data.parse_rent_text("Comuna 1 548.005 726.970 1.048.409")


def _zip(tmp_path, quarter=2):
    hh = ("CODUSU;ANO4;TRIMESTRE;AGLOMERADO;II7;IX_TOT;ITF;PONDIH\n"
          f"A;2026;{quarter};32;3;2;1000;10\nB;2026;{quarter};33;3;2;1000;10\n")
    ind = "AGLOMERADO;ESTADO;P21;PONDIIO\n32;1;500;5\n32;2;0;5\n33;1;700;5\n"
    p = tmp_path / "eph.zip"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("usu_hogar_T226.txt", hh)
        z.writestr("usu_individual_T226.txt", ind)
    return p


def test_load_eph_keeps_caba_and_employed(tmp_path):
    hh, ind = data.load_eph(_zip(tmp_path))
    assert hh["CODUSU"].tolist() == ["A"]
    assert ind["P21"].tolist() == [500]


def test_load_eph_missing_member_file(tmp_path):
    p = tmp_path / "eph.zip"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("usu_hogar_T226.txt", "CODUSU;ANO4;TRIMESTRE;AGLOMERADO;II7;IX_TOT;ITF;PONDIH\n")
    with pytest.raises(ValueError, match="usu_individual"):
        data.load_eph(p)


def test_load_wages(tmp_path):
    p = tmp_path / "w.csv"
    p.write_text("indice_tiempo,indice_salarios\n2026-02-01,110.5\n2026-01-01,100\n")
    s = data.load_wages(p)
    assert s.tolist() == [100.0, 110.5]
    assert s.index[0] == pd.Period("2026-01", freq="M")


def test_load_eph_checks_quarter(tmp_path):
    with pytest.raises(ValueError):
        data.load_eph(_zip(tmp_path, quarter=1))


def test_load_cpi(tmp_path):
    p = tmp_path / "cpi.csv"
    p.write_text("Codigo;Descripcion;Clasificador;Periodo;Indice_IPC;v_m_IPC;v_i_a_IPC;Region\n"
                 "0;NIVEL GENERAL;x;202602;105,5;1;1;GBA\n"
                 "0;NIVEL GENERAL;x;202601;100;1;1;GBA\n"
                 "0;NIVEL GENERAL;x;202601;90;1;1;Pampeana\n"
                 "01;Alimentos;x;202601;80;1;1;GBA\n", encoding="latin-1")
    s = data.load_cpi(p)
    assert s.tolist() == [100.0, 105.5]
    assert s.index[0] == pd.Period("2026-01", freq="M")
