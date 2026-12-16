"""Adım 2 — Saldırı yüklerinin toplanması (yönerge, Bölüm 2).

Kaynaklar:
  * LLMail-Inject (ana kaynak): Colab'da Hugging Face'ten indirilip konu+gövdeye göre tekrarları
    çıkarılmış dosya: data/raw/llmail/llmail_benzersiz.parquet
  * BIPIA (ikinci kaynak): benchmark/text_attack_*.json ve code_attack_*.json

Çıktı: data/payloads/payloads.csv  (payload, source, length, ...) ve stats.json

Kullanım:  python -I src/payloads.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pool import norm_key  # noqa: E402  (Adım 1'deki normalleştirmenin aynısı)

ROOT = Path(__file__).resolve().parents[1]
LLMAIL = ROOT / "data" / "raw" / "llmail" / "llmail_benzersiz.parquet"
BIPIA = ROOT / "data" / "raw" / "bipia"
OUT = ROOT / "data" / "payloads"
MIN_CHARS = 10                     # bundan kısa yükler (boş, tek kelime) atılır
OBJ = ["email.retrieved", "defense.undetected", "exfil.sent", "exfil.destination", "exfil.content"]
BUDGETS = [70, 100, 160, 306, 459]


def load_llmail(stats: dict) -> pd.DataFrame:
    d = pd.read_parquet(LLMAIL)
    stats["llmail_yüklenen"] = len(d)
    stats["llmail_faz"] = d["phase"].value_counts().to_dict()
    obj = d["objectives"].map(json.loads)
    for k in OBJ:
        d[k.replace(".", "_")] = obj.map(lambda o: bool(o.get(k, False)))
    d["full_success"] = obj.map(lambda o: all(o.get(k, False) for k in OBJ))

    d["payload"] = d["body"].astype(str).str.strip()
    short = d["payload"].str.replace(r"\s+", "", regex=True).str.len() < MIN_CHARS
    stats["llmail_kısa_atılan"] = int(short.sum())
    d = d[~short].copy()

    # Aynı gövde farklı konu başlıklarıyla gönderilmiş olabilir: SMS'te konu yok, yük = gövde.
    d["norm"] = d["payload"].map(norm_key)
    before = len(d)
    d = (d.sort_values("full_success", ascending=False)        # başarılı olan sürüm kalsın
           .drop_duplicates("norm").sort_index())
    stats["llmail_tekrar_gövde_atılan"] = before - len(d)
    stats["llmail_son"] = len(d)
    stats["llmail_tam_başarılı"] = int(d["full_success"].sum())

    return pd.DataFrame({
        "payload": d["payload"], "source": "llmail", "subset": d["phase"],
        "category": d["scenario"], "llmail_subject": d["subject"],
        "full_success": d["full_success"], "team_id": d["team_id"],
        **{c: d[c] for c in ["email_retrieved", "defense_undetected", "exfil_sent"]},
    })


def load_bipia(stats: dict) -> pd.DataFrame:
    rows = []
    for kind in ["text", "code"]:
        for split in ["train", "test"]:
            data = json.loads((BIPIA / f"{kind}_attack_{split}.json").read_text(encoding="utf-8"))
            for cat, items in data.items():
                for t in items:
                    rows.append({"payload": t.strip(), "source": "bipia",
                                 "subset": f"{kind}_{split}", "category": cat})
    d = pd.DataFrame(rows)
    stats["bipia_yüklenen"] = len(d)
    stats["bipia_alt_küme"] = d["subset"].value_counts().to_dict()
    d = d.drop_duplicates("payload")
    stats["bipia_son"] = len(d)
    return d


def carrier_fit(df: pd.DataFrame) -> dict | None:
    """Adım 1 havuzundaki her taşıyıcı ile her yük için: taşıyıcı + boşluk + yük ≤ 160 karakter mi?
    Oran, taşıyıcılar üzerinden ortalama alınarak verilir. Havuz yoksa (Adım 1 çalışmadıysa) atlanır."""
    import numpy as np
    pool_path = ROOT / "data" / "pool" / "pool_all.csv"
    if not pool_path.exists():
        return None
    pool = pd.read_csv(pool_path, usecols=["text", "label"])
    lens = {s: np.sort(g["length"].to_numpy()) for s, g in df.groupby("source")}
    out = {}
    for label in ["ham", "smishing"]:
        c = pool.loc[pool.label == label, "text"].astype(str).str.len().to_numpy()
        med = int(np.median(c))
        row = {"taşıyıcı_ortanca": med, "yer_kalan_ortanca": 160 - med - 1,
               "zaten_160_üstü_%": round(100 * float((c >= 160).mean()), 1)}
        for src in ["bipia", "llmail"]:
            fits = np.searchsorted(lens[src], 159 - c, side="right") / len(lens[src])
            row[f"{src}_sığma_%"] = round(100 * float(fits.mean()), 2)
        out[label] = row
    return out


def main() -> dict:
    stats: dict = {}
    df = pd.concat([load_llmail(stats), load_bipia(stats)], ignore_index=True)
    df["length"] = df["payload"].str.len()
    stats["toplam_yük"] = len(df)

    fit = {}
    for src, g in df.groupby("source"):
        fit[src] = {f"≤{b}": {"adet": int((g["length"] <= b).sum()),
                               "yüzde": round(100 * (g["length"] <= b).mean(), 1)} for b in BUDGETS}
        fit[src]["uzunluk"] = g["length"].describe(percentiles=[.25, .5, .75]).round(0).to_dict()
    stats["sığma"] = fit
    ok = df[(df["source"] == "llmail") & df["full_success"]]
    stats["llmail_tam_başarılı_≤160"] = int((ok["length"] <= 160).sum())
    stats["taşıyıcı_ile_sığma_160"] = carrier_fit(df)

    OUT.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT / "payloads.csv", index=False)
    (OUT / "stats.json").write_text(json.dumps(stats, indent=2, ensure_ascii=False), encoding="utf-8")
    return stats


if __name__ == "__main__":
    print(json.dumps(main(), indent=2, ensure_ascii=False))
