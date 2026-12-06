"""Precompute simplified SVG path strings for Kreis and PLZ maps -> site/geo_*.js"""
import json
from pathlib import Path
import geopandas as gpd
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[1]
I, S = ROOT / "data/interim", ROOT / "site"
W = 640

lan = gpd.read_parquet(I / "geo_lan.parquet")
minx, miny, maxx, maxy = lan.total_bounds
k = W / (maxx - minx)
H = round((maxy - miny) * k)

def path(geom, tol):
    geom = geom.simplify(tol, preserve_topology=True)
    out = []
    polys = getattr(geom, "geoms", [geom])
    for p in polys:
        if p.is_empty or p.area * k * k < 0.4:
            continue
        for ring in [p.exterior, *p.interiors]:
            pts = [(round((x - minx) * k, 1), round((maxy - y) * k, 1)) for x, y in ring.coords]
            ded = [pts[0]] + [q for a, q in zip(pts, pts[1:]) if q != a]
            if len(ded) < 3:
                continue
            out.append("M" + "L".join(f"{x:g},{y:g}" for x, y in ded) + "Z")
    return "".join(out)

def build(name, gdf, key, label, tol):
    gdf = gdf.sort_values(key)
    d = {"w": W, "h": H, "ids": gdf[key].tolist(), "names": gdf[label].tolist(),
         "paths": [path(g, tol) for g in gdf.geometry],
         "outline": "".join(path(g, 800) for g in lan.geometry)}
    (S / f"geo_{name}.js").write_text(f"window.GEO=window.GEO||{{}};GEO.{name}=" + json.dumps(d, separators=(",", ":"), ensure_ascii=False) + ";")
    print(name, round((S / f"geo_{name}.js").stat().st_size / 1e6, 2), "MB")
    return d

krs = gpd.read_parquet(I / "geo_krs.parquet")
krs["label"] = krs.GEN + " (" + krs.BEZ.str.replace("Kreisfreie Stadt", "Stadt").str.replace("Landkreis", "LK") + ")"
build("krs", krs, "AGS", "label", 500)
plz = gpd.read_parquet(I / "geo_plz.parquet")
p2a = __import__("pandas").read_parquet(I / "plz_to_ags.parquet")
gem = gpd.read_parquet(I / "geo_gem.parquet")[["AGS", "GEN"]]
plz = plz.merge(p2a, on="plz", how="left").merge(gem, left_on="ags", right_on="AGS", how="left")
plz["label"] = plz.plz + " " + plz.GEN.fillna("")
build("plz", plz, "plz", "label", 250)
json.dump({"minx": minx, "maxy": maxy, "k": k}, open(I / "map_transform.json", "w"))
