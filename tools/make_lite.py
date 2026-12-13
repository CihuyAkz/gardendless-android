#!/usr/bin/env python3
"""Buat paket game *Lite* dari paket *Full* (pvzge_web-master.zip).

Kenapa ada skrip ini
--------------------
Paket Lite bawaan upstream mengganti seluruh atlas PNG dengan tekstur ASTC 12x12
dan TIDAK menyisakan PNG cadangan (metadata `fmt` hanya berisi `.astc`). Di
perangkat / WebView yang tidak mengekspos ekstensi WebGL
`WEBGL_compressed_texture_astc`, engine tidak menemukan format yang bisa dipakai
sehingga tekstur gagal dimuat dan game tidak tampil.

Skrip ini membuat Lite yang tidak bergantung pada ASTC: atlas PNG di
`assets/resources/native/` dikonversi ke WebP (lossy, alpha tetap terjaga), lalu
metadata `fmt` di folder `import/` diarahkan ke ekstensi `.webp`. WebP didekode
oleh WebView sendiri, jadi berjalan di semua perangkat, dan hasilnya lebih tajam
daripada ASTC 12x12 dengan ukuran sebanding.

Aturan pemetaan (diverifikasi terhadap paket v0.16.31)
-----------------------------------------------------
* `native/XX/<id>.png` + `import/XX/<id>.json` yang memuat tepat `"fmt":"0"`
  (kode ekstensi `.png`) -> PNG jadi `.webp`, `fmt` jadi `"4"` (indeks `.webp`
  pada `ImageAsset.extnames` = [.png, .jpg, .jpeg, .bmp, .webp, .pvr, .pkm, .astc]).
* PNG sub-aset berinisial `<uuid>@<a>@<b>.png` tidak punya JSON bernama sama;
  metadatanya ada di satu JSON "paket" yang berisi beberapa `"fmt":"0"`.
  Dikonversi hanya jika jumlahnya cocok persis, kalau tidak dibiarkan apa adanya.
* Aset dengan `fmt` multi-format (mis. `7@96_6@1026_0_5@1025`) dibiarkan: PNG-nya
  memang cadangan yang dipilih engine.

Pemakaian:  make_lite.py <full.zip> <lite.zip> [--quality 85] [--jobs N]
"""
import argparse
import io
import os
import re
import sys
import time
import zipfile
from multiprocessing import Pool

from PIL import Image

NATIVE = "/native/"
IMPORT = "/import/"
FMT_PNG = '"fmt":"0"'
FMT_WEBP = '"fmt":"4"'
IMAGE_ASSET_HEADER = b'[1,0,0,["cc.ImageAsset"]'

_zip = None  # ZipFile per proses pekerja


def _convert(task):
    """Dijalankan di proses pekerja: baca satu PNG dan kembalikan bytes WebP."""
    global _zip
    src_path, name, quality = task
    if _zip is None:
        _zip = zipfile.ZipFile(src_path)
    with Image.open(io.BytesIO(_zip.read(name))) as im:
        im.load()
        if im.mode not in ("RGB", "RGBA"):
            im = im.convert("RGBA" if "A" in im.getbands() or im.mode == "P" else "RGB")
        out = io.BytesIO()
        im.save(out, "WEBP", quality=quality, method=4, alpha_quality=100)
    return name, out.getvalue()


def plan(zin):
    """Tentukan PNG yang dikonversi dan JSON yang diubah. Mengembalikan (png_set, json_set)."""
    names = set(zin.namelist())
    png_targets, json_targets = set(), set()

    native_pngs = [n for n in names if n.endswith(".png") and NATIVE in n]
    orphans = []  # PNG tanpa JSON bernama sama
    for png in native_pngs:
        js = png.replace(NATIVE, IMPORT)[:-4] + ".json"
        if js not in names:
            orphans.append(png)
            continue
        data = zin.read(js)
        # hanya ImageAsset yang formatnya persis satu entri ".png"
        if data.startswith(IMAGE_ASSET_HEADER) and data.count(b'"fmt"') == 1 and FMT_PNG.encode() in data:
            png_targets.add(png)
            json_targets.add(js)

    # JSON "paket": bukan ImageAsset tunggal, tetapi memuat entri fmt
    pack_jsons = []
    for n in names:
        if IMPORT in n and n.endswith(".json"):
            data = zin.read(n)
            if data.count(b'"fmt"') and not data.startswith(IMAGE_ASSET_HEADER):
                pack_jsons.append((n, data))
    pack_slots = sum(d.count(FMT_PNG.encode()) for _, d in pack_jsons)
    pack_all_png = all(d.count(b'"fmt"') == d.count(FMT_PNG.encode()) for _, d in pack_jsons)
    if orphans and pack_jsons and pack_all_png and pack_slots == len(orphans):
        png_targets.update(orphans)
        json_targets.update(n for n, _ in pack_jsons)
    elif orphans or pack_jsons:
        print(
            f"PERINGATAN: sub-aset tidak cocok (PNG yatim={len(orphans)}, "
            f"slot fmt di paket={pack_slots}); dibiarkan sebagai PNG.",
            file=sys.stderr,
        )
    return png_targets, json_targets


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src")
    ap.add_argument("dst")
    ap.add_argument("--quality", type=int, default=85)
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 2)
    ap.add_argument("--limit", type=int, default=0, help="(debug) hanya konversi N PNG pertama")
    args = ap.parse_args()

    t0 = time.time()
    zin = zipfile.ZipFile(args.src)
    png_targets, json_targets = plan(zin)
    if not png_targets:
        sys.exit("Tidak ada PNG yang bisa dikonversi; struktur paket berubah?")

    if args.limit:
        # Mode uji: batasi PNG, lalu hanya JSON "sederhana" yang pasangannya ikut dikonversi
        keep = set(sorted(png_targets)[: args.limit])
        json_targets = {png.replace(NATIVE, IMPORT)[:-4] + ".json" for png in keep} & json_targets
        png_targets = {p for p in keep if p.replace(NATIVE, IMPORT)[:-4] + ".json" in json_targets}

    print(f"Mengonversi {len(png_targets)} PNG -> WebP (q={args.quality}, jobs={args.jobs})")

    webp = {}
    tasks = [(args.src, n, args.quality) for n in sorted(png_targets)]
    with Pool(args.jobs) as pool:
        for i, (name, data) in enumerate(pool.imap_unordered(_convert, tasks, chunksize=1), 1):
            webp[name] = data
            if i % 50 == 0 or i == len(tasks):
                print(f"  {i}/{len(tasks)}  ({time.time() - t0:.0f}s)", flush=True)

    fmt_rewrites = 0
    with zipfile.ZipFile(args.dst, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zout:
        for info in zin.infolist():
            name = info.filename
            if name in png_targets:
                zi = zipfile.ZipInfo(name[:-4] + ".webp", info.date_time)
                zi.compress_type = zipfile.ZIP_STORED  # WebP sudah terkompresi
                zi.external_attr = info.external_attr
                zout.writestr(zi, webp.pop(name))
                continue
            data = b"" if info.is_dir() else zin.read(name)
            if name in json_targets:
                text = data.decode("utf-8")
                fmt_rewrites += text.count(FMT_PNG)
                data = text.replace(FMT_PNG, FMT_WEBP).encode("utf-8")
            zi = zipfile.ZipInfo(name, info.date_time)
            zi.compress_type = info.compress_type
            zi.external_attr = info.external_attr
            zout.writestr(zi, data)

    # Verifikasi: tiap PNG yang diganti harus punya satu slot fmt yang diganti
    if fmt_rewrites != len(png_targets):
        os.remove(args.dst)
        sys.exit(f"Tidak konsisten: {len(png_targets)} PNG diganti tetapi {fmt_rewrites} fmt diubah")
    with zipfile.ZipFile(args.dst) as z:
        bad = z.testzip()
        if bad:
            os.remove(args.dst)
            sys.exit(f"ZIP hasil rusak pada: {bad}")
        left = [n for n in z.namelist() if NATIVE in n and n.endswith(".png")]

    mb = lambda p: os.path.getsize(p) / 1e6
    print(
        f"Selesai dalam {time.time() - t0:.0f}s: {mb(args.src):.0f} MB -> {mb(args.dst):.0f} MB, "
        f"{len(png_targets)} PNG dikonversi, {len(left)} PNG native dipertahankan"
    )


if __name__ == "__main__":
    main()
