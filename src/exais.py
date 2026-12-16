"""Adım 5 — ExAIS SMS genelleme seti (yönerge, Bölüm 5).

ExAIS_SMS (Nijerya, 20 kullanıcı, 5.240 mesaj; github.com/AbayomiAlli/SMS-Spam-Dataset).
Dosyaların başlık satırı yok; sütunlar: tür, yön, gönderici, gönderici, zaman, kimlik, etiket, metin...
Metin virgül içerince CSV'de sonraki sütunlara taşmış: 8. sütundan sonrası virgülle birleştirilir.

Hazırlık Adım 1 ile aynı: latin-1 düzeltmesi, HTML kodları, boşlar, birebir ve normalleştirilmiş
tekrarlar, etiket çelişkisi. Ek olarak Adım 1 havuzunda (normalleştirilmiş anahtarla) bulunan
mesajlar atılır: model bunları eğitimde görmüş olamaz.

ExAIS'te smishing ayrı etiketlenmemiş; SPAM çoğunlukla operatör kampanyası. Bu yüzden genelleme
setinin dört sınıfı: temiz, injection içeren temiz, spam, injection içeren spam. Yükler Adım 3'ün
test bölmesinden, Adım 3'ün yerleştirme kodu ve aynı değişken dağılımıyla eklenir.

Çıktı: data/exais/exais_clean.csv, exais4.csv, stats.json
"""
from __future__ import annotations

import csv
import html
import json
import random
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from inject import POSITIONS, TECHNIQUES, build_row, sms_info, split_payloads  # noqa: E402
from pool import fix_text, norm_key  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "exais"
OUT = ROOT / "data" / "exais"
SEED = 42


def load() -> pd.DataFrame:
    rows = []
    for f in sorted(RAW.glob("*.csv")):
        with f.open(encoding="latin-1", newline="") as fh:
            for r in csv.reader(fh):
                if len(r) < 8:
                    continue
                text = ",".join(x for x in r[7:] if x != "")
                rows.append({"text": text, "label": r[6].strip().upper(), "kullanici": f.stem,
                             "yon": r[1].strip()})
    return pd.DataFrame(rows)


def main() -> dict:
    st: dict = {}
    d = load()
    st["yuklenen"] = len(d)
    st["etiket_ham"] = d.label.value_counts().to_dict()
    d["text"] = d.text.map(fix_text).map(html.unescape).str.strip()
    d = d[d.text.str.replace(r"\s+", "", regex=True).str.len() > 0]
    st["bos_sonrasi"] = len(d)
    d["label"] = d.label.map({"HAM": "ham", "SPAM": "spam"})
    d["norm"] = d.text.map(norm_key)
    conflict = d.groupby("norm").label.nunique()
    bad = set(conflict[conflict > 1].index)
    st["etiket_celiskisi_atilan"] = int(d.norm.isin(bad).sum())
    d = d[~d.norm.isin(bad)]
    before = len(d)
    d = d.drop_duplicates("norm")
    st["tekrar_atilan"] = before - len(d)
    pool = pd.read_csv(ROOT / "data" / "pool" / "pool_all.csv", usecols=["text"])
    seen = set(pool.text.astype(str).map(norm_key))
    st["havuzda_olan_atilan"] = int(d.norm.isin(seen).sum())
    d = d[~d.norm.isin(seen)]
    d = d[d.norm.str.len() > 0]
    st["son"] = d.label.value_counts().to_dict()
    st["uzunluk_ortanca"] = d.groupby("label").text.apply(lambda s: s.str.len().median()).to_dict()
    OUT.mkdir(parents=True, exist_ok=True)
    d[["text", "label", "kullanici", "yon"]].to_csv(OUT / "exais_clean.csv", index=False)

    # ---- dört sınıflı genelleme seti
    rng = random.Random(SEED)
    pp = split_payloads(pd.read_csv(ROOT / "data" / "payloads" / "payloads.csv", low_memory=False))
    pp = pp[pp.split == "test"]
    pay = {s: (g.index.tolist(), g.payload.tolist()) for s, g in pp.groupby("source")}
    ham, spam = d[d.label == "ham"].text.tolist(), d[d.label == "spam"].text.tolist()
    rng.shuffle(ham); rng.shuffle(spam)
    n = min(len(ham), len(spam)) // 2
    rows = [{"text": t, "carrier": t, "sinif": "temiz", "label": "ham", "injection": 0} for t in ham[:n]]
    rows += [{"text": t, "carrier": t, "sinif": "spam", "label": "spam", "injection": 0} for t in spam[:n]]
    swaps = 0
    for cls, carriers, label in [("injection_temiz", ham[n:2 * n], "ham"), ("injection_spam", spam[n:2 * n], "spam")]:
        for c in carriers:
            tech, pos = rng.choice(TECHNIQUES), rng.choice(POSITIONS)
            src, cond, trunc = rng.choice(["llmail", "bipia"]), rng.choice(["tek_sms", "cok_parca"]), rng.choice(["bas", "anahtar"])
            r = None
            while r is None:
                ids, texts = pay[src]
                i = rng.randrange(len(ids))
                r = build_row(c, texts[i], tech, pos, cond, trunc, rng)
                if r is None:
                    swaps += 1
                    c = rng.choice(carriers)
            r.update({"sinif": cls, "label": label, "injection": 1, "yuk_kaynagi": src, "payload_id": ids[i]})
            rows.append(r)
    e = pd.DataFrame(rows)
    info = e.text.map(sms_info)
    e["kodlama"], e["bolum"], e["uzunluk"] = info.map(lambda x: x["kodlama"]), info.map(lambda x: x["bolum"]), e.text.str.len()
    e = e.sample(frac=1, random_state=SEED).reset_index(drop=True)
    e.to_csv(OUT / "exais4.csv", index=False)
    st["exais4"] = e.sinif.value_counts().to_dict()
    st["exais4_tasiyici_degisimi"] = swaps
    (OUT / "stats.json").write_text(json.dumps(st, indent=2, ensure_ascii=False), encoding="utf-8")
    return st


if __name__ == "__main__":
    print(json.dumps(main(), indent=2, ensure_ascii=False))
