"""Download and parse the three official sources.

- IDECBA (Buenos Aires City statistics institute), "Dinamica del mercado de alquiler de
  departamentos", 3rd quarter 2026, Informe de resultados 2071 (PDF, published 12 Nov 2026).
  Average listed rent of used 1, 2 and 3 room apartments, city total and by comuna.
- INDEC, Encuesta Permanente de Hogares (EPH), 2nd quarter 2026 microdata (household and
  individual files).
- INDEC, CPI by division and region (serie_ipc_divisiones.csv), Greater Buenos Aires level.
- INDEC, indice de salarios (total wage index, monthly), through the national open-data
  series API (apis.datos.gob.ar, series id 149.1_TL_INDIIOS_OCTU_0_21).
"""
import hashlib
import io
import json
import re
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests

DATA = Path(__file__).resolve().parent.parent / "data"

RENT_PDF_URL = ("https://www.estadisticaciudad.gob.ar/eyc/wp-content/uploads/2026/11/"
                "ir_2026_2071.pdf")
RENT_PAGE_URL = ("https://www.estadisticaciudad.gob.ar/eyc/publicaciones/dinamica-del-mercado-de-"
                 "alquiler-de-departamentos-ciudad-de-buenos-aires-3er-trimestre-de-2026/")
RENT_QUARTER = "2026Q3"
EPH_URL = "https://www.indec.gob.ar/ftp/cuadros/menusuperior/eph/EPH_usu_2_Trim_2026_txt.zip"
EPH_QUARTER = "2026Q2"
CPI_URL = "https://www.indec.gob.ar/ftp/cuadros/economia/serie_ipc_divisiones.csv"
WAGE_URL = ("https://apis.datos.gob.ar/series/api/series/?ids=149.1_TL_INDIIOS_OCTU_0_21"
            "&format=csv&start_date=2016-01-01&limit=1000")

FILES = {"rent": "ir_2026_2071.pdf", "eph": "EPH_usu_2_Trim_2026_txt.zip",
         "cpi": "serie_ipc_divisiones.csv", "wage": "indice_salarios.csv"}
URLS = {"rent": RENT_PDF_URL, "eph": EPH_URL, "cpi": CPI_URL, "wage": WAGE_URL}
KINDS = {"rent": "pdf", "eph": "zip", "cpi": "csv", "wage": "csv"}
MANIFEST = "manifest.json"
USER_AGENT = "alquiler-accesible/1.0 (research script; python-requests)"

CABA_AGLOMERADO = 32
UNITS = ["1 room", "2 rooms", "3 rooms"]


def check_content(content, kind):
    """Reject an HTML error page (or anything else) saved under the wrong type."""
    head = content[:512].lstrip().lower()
    if kind == "pdf" and not content.startswith(b"%PDF"):
        raise ValueError("expected a PDF, got something else")
    if kind == "zip" and not content.startswith(b"PK"):
        raise ValueError("expected a zip file, got something else")
    if kind == "csv" and (head.startswith(b"<") or b"<html" in head):
        raise ValueError("expected a CSV, got an HTML page")


def _entry(key, path, downloaded_at):
    data = path.read_bytes()
    return {"url": URLS[key], "file": path.name, "downloaded_at": downloaded_at,
            "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def read_manifest(data_dir=None):
    p = (data_dir or DATA) / MANIFEST
    return json.loads(p.read_text()) if p.exists() else {}


def download(force=False, data_dir=None):
    """Fetch the raw files into data/ (skips files already present unless force).

    Writes data/manifest.json with URL, download time (UTC), size and SHA-256 of each file.
    Files found on disk without a manifest entry are recorded with their modification time.
    """
    data_dir = data_dir or DATA
    data_dir.mkdir(exist_ok=True)
    manifest = read_manifest(data_dir)
    for key, name in FILES.items():
        path = data_dir / name
        if path.exists() and not force:
            if key not in manifest or manifest[key]["sha256"] != _entry(key, path, "")["sha256"]:
                mtime = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc)
                manifest[key] = _entry(key, path, mtime.isoformat(timespec="seconds"))
            continue
        r = requests.get(URLS[key], timeout=30, headers={"User-Agent": USER_AGENT})
        r.raise_for_status()
        check_content(r.content, KINDS[key])
        path.write_bytes(r.content)
        manifest[key] = _entry(key, path,
                               datetime.now(timezone.utc).isoformat(timespec="seconds"))
    (data_dir / MANIFEST).write_text(json.dumps(manifest, indent=2))
    return manifest


# ---------------------------------------------------------------- rents (IDECBA PDF)
_NUM = r"(///|\d{1,3}(?:\.\d{3})+)"
_COMUNA_ROW = re.compile(rf"Comuna (\d{{1,2}}) {_NUM} {_NUM} {_NUM}")
_TOTAL_ROW = re.compile(rf"Total {_NUM} {_NUM} {_NUM}")
_YOY_ROW = re.compile(r"(\d) ambientes? \d{1,3}(?:\.\d{3})+ (-?\d+,\d) ")


def _to_num(s):
    return float("nan") if s == "///" else float(s.replace(".", ""))


def parse_rent_text(text):
    """Parse table C.4 (average listed rent by comuna) from the PDF page text.

    Returns a DataFrame indexed by area ("City total", "Comuna 1", ...) with one column per
    unit size, in pesos per month. "///" (too few listings to publish) becomes NaN.
    """
    rows = {}
    total = _TOTAL_ROW.search(text)
    if total is None:
        raise ValueError("city total row not found in rent table")
    rows["City total"] = [_to_num(x) for x in total.groups()]
    for m in _COMUNA_ROW.finditer(text):
        key, vals = f"Comuna {int(m.group(1))}", [_to_num(x) for x in m.groups()[1:]]
        if key in rows and rows[key] != vals:
            raise ValueError(f"{key} matched twice with different values")
        rows[key] = vals
    out = pd.DataFrame.from_dict(rows, orient="index", columns=UNITS)
    if len(out) != 16:
        raise ValueError(f"expected city total and 15 comunas, found {len(out)} rows")
    return out


def parse_rent_yoy(text):
    """Parse the year-on-year % change of the average listed rent by unit (table C.2)."""
    out = {}
    for m in _YOY_ROW.finditer(text):
        unit = UNITS[int(m.group(1)) - 1]
        out.setdefault(unit, float(m.group(2).replace(",", ".")) / 100)
    if set(out) != set(UNITS):
        raise ValueError(f"table C.2 year-on-year changes not found for all units: {out}")
    return pd.Series(out)[UNITS]


def _pdf_page_text(path, marker):
    import pdfplumber

    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            text = page.extract_text() or ""
            if marker in text:
                return text
    raise ValueError(f"'{marker}' not found in the PDF")


def load_rents(path=None):
    return parse_rent_text(_pdf_page_text(path or DATA / FILES["rent"], "C.4 Precio promedio"))


def load_rent_yoy(path=None):
    return parse_rent_yoy(_pdf_page_text(path or DATA / FILES["rent"], "C.2 Precio promedio"))


# ---------------------------------------------------------------- EPH microdata
def _read_eph(zf, prefix, cols):
    names = [n for n in zf.namelist() if Path(n).name.lower().startswith(prefix)]
    if not names:
        raise ValueError(f"no file starting with '{prefix}' in the EPH zip: {zf.namelist()}")
    name = names[0]
    with zf.open(name) as f:
        df = pd.read_csv(io.TextIOWrapper(f, encoding="latin-1"), sep=";", usecols=cols,
                         low_memory=False)
    return df


def load_eph(path=None):
    """CABA households and employed workers from the EPH zip.

    households: ITF (total household income, pesos/month), IX_TOT (members), II7 (tenure,
    3 = renter), PONDIH (income weight, already corrected by INDEC for income non-response).
    workers: P21 (monthly income from main job) and PONDIIO weight, employed (ESTADO 1).
    """
    path = path or DATA / FILES["eph"]
    with zipfile.ZipFile(path) as zf:
        hh = _read_eph(zf, "usu_hogar", ["CODUSU", "ANO4", "TRIMESTRE", "AGLOMERADO", "II7",
                                         "IX_TOT", "ITF", "PONDIH"])
        ind = _read_eph(zf, "usu_individual", ["AGLOMERADO", "ESTADO", "P21", "PONDIIO"])
    hh = hh[hh["AGLOMERADO"] == CABA_AGLOMERADO].copy()
    ind = ind[(ind["AGLOMERADO"] == CABA_AGLOMERADO) & (ind["ESTADO"] == 1)].copy()
    quarters = {f"{a}Q{t}" for a, t in zip(hh["ANO4"], hh["TRIMESTRE"])}
    if quarters != {EPH_QUARTER}:
        raise ValueError(f"EPH file is for {quarters}, expected {EPH_QUARTER}")
    return hh, ind


# ---------------------------------------------------------------- CPI
def load_cpi(path=None):
    """Monthly CPI index, Greater Buenos Aires, general level. Index is a Series by Period."""
    path = path or DATA / FILES["cpi"]
    df = pd.read_csv(path, sep=";", encoding="latin-1", dtype=str)
    df = df[(df["Codigo"] == "0") & (df["Region"] == "GBA")]
    idx = pd.PeriodIndex(pd.to_datetime(df["Periodo"], format="%Y%m"), freq="M")
    s = pd.Series(df["Indice_IPC"].str.replace(",", ".").astype(float).values, index=idx)
    return s.sort_index()


# ---------------------------------------------------------------- wage index
def load_wages(path=None):
    """Monthly INDEC wage index (indice de salarios, total). Series indexed by Period."""
    path = path or DATA / FILES["wage"]
    df = pd.read_csv(path)
    idx = pd.PeriodIndex(pd.to_datetime(df["indice_tiempo"]), freq="M")
    return pd.Series(df["indice_salarios"].astype(float).values, index=idx).sort_index()
