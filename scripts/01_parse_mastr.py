"""Stream-parse selected tables from the MaStR Gesamtdatenexport zip into parquet.

Usage: python scripts/01_parse_mastr.py data/raw/mastr/mastr.zip data/interim/mastr [n_workers]
Parses EinheitenSolar_*.xml, EinheitenStromSpeicher_*.xml, AnlagenStromSpeicher_*.xml,
EinheitenWind.xml (light), Katalogwerte.xml, Katalogkategorien.xml.
"""
import sys, zipfile, re, io
from pathlib import Path
import xml.etree.ElementTree as ET
import pandas as pd

zpath, outdir = Path(sys.argv[1]), Path(sys.argv[2])
outdir.mkdir(parents=True, exist_ok=True)
TABLES = {
    "EinheitenSolar": "solar",
    "EinheitenStromSpeicher": "speicher",
    "AnlagenStromSpeicher": "anlagen_speicher",
    "EinheitenWind": "wind",
    "Katalogwerte": "katalogwerte",
    "Katalogkategorien": "katalogkategorien",
}

def parse(fobj):
    rows, depth, root = [], 0, None
    for ev, el in ET.iterparse(fobj, events=("start", "end")):
        if ev == "start":
            depth += 1
            if root is None:
                root = el
            continue
        depth -= 1
        if depth == 1:  # end of a record (root > record > field)
            rows.append({c.tag: c.text for c in el})
            root.clear()
    return rows

def work(name):
    base = re.sub(r"(_\d+)?\.xml$", "", name)
    target = outdir / TABLES[base] / (Path(name).stem + ".parquet")
    if target.exists():
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zpath) as z, z.open(name) as f:
        rows = parse(f)
    df = pd.DataFrame(rows).astype("string")
    df.to_parquet(target, index=False)
    print(name, len(df), flush=True)

if __name__ == "__main__":
    from multiprocessing import Pool
    with zipfile.ZipFile(zpath) as z:
        names = [n for n in z.namelist() if re.sub(r"(_\d+)?\.xml$", "", n) in TABLES]
    with Pool(int(sys.argv[3]) if len(sys.argv) > 3 else 4) as pool:
        pool.map(work, names, chunksize=1)
