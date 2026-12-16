"""Adım 1 — SMS havuzunun hazırlanması (yönerge, Bölüm 1).

Kaynaklar: NUS SMS Corpus, Mishra & Soni, Smishtank, UCI SMS Spam Collection.
Adımlar:
  1. Her kaynağı ortak biçime çevir: text, label (ham / spam / smishing), source
  2. Setleri birleştir
  3. Birebir aynı mesajları ayıkla
  4. Normalleştirilmiş metni aynı olan mesajları ayıkla (büyük/küçük harf, noktalama, boşluk farkı)
  5. Birbirine çok benzeyen mesajları ayıkla (MinHash, karakter 5-gram, Jaccard >= JACCARD)
  6. Aynı mesaj farklı kaynaklarda farklı etiketlenmişse etiketi çöz
  7. Eğitim / doğrulama / test bölmelerini ancak bu temizlikten sonra yap

Kullanım:  python -I src/pool.py   (proje kök klasöründen)
"""
from __future__ import annotations

import html
import json
import re
import unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path

import pandas as pd
from datasketch import MinHash, MinHashLSH
from sklearn.model_selection import train_test_split

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "pool"
SEED = 42
JACCARD = 0.85          # yakın tekrar eşiği
NUM_PERM = 128
SOURCE_ORDER = ["uci", "mishra", "smishtank", "nus"]   # temsilci mesaj seçiminde öncelik
LABEL_RANK = {"ham": 0, "spam": 1, "smishing": 2}


# ----------------------------------------------------------------------------- kodlama
def fix_text(s: str) -> str:
    """latin-1 olarak okunmuş metni düzeltir (karışık UTF-8 / Windows-1252 dosyalar için)."""
    s = str(s)
    for _ in range(3):
        try:
            b = s.encode("latin-1")
        except UnicodeEncodeError:
            break
        try:
            t = b.decode("utf-8")
        except UnicodeDecodeError:
            t = "".join(bytes([ord(c)]).decode("cp1252", errors="ignore") or c
                        if 0x80 <= ord(c) <= 0x9F else c for c in s)
        if t == s:
            break
        s = t
    return s


# ----------------------------------------------------------------------------- yükleyiciler
def load_uci() -> pd.DataFrame:
    rows = []
    with open(RAW / "uci" / "SMSSpamCollection", encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\r\n")
            if line:
                lab, _, txt = line.partition("\t")
                rows.append((txt, lab.strip().lower()))
    return pd.DataFrame(rows, columns=["text", "label"]).assign(source="uci")


def load_mishra() -> pd.DataFrame:
    d = pd.read_csv(RAW / "mishra" / "Dataset_5971.csv", encoding="latin-1", dtype=str,
                    keep_default_na=False)
    return pd.DataFrame({"text": d["TEXT"].map(fix_text),
                         "label": d["LABEL"].str.strip().str.lower(), "source": "mishra"})


def load_smishtank() -> pd.DataFrame:
    d = pd.read_csv(RAW / "smishtank" / "analysisdataset.csv", encoding="latin-1", dtype=str,
                    keep_default_na=False)
    return pd.DataFrame({"text": d["MainText"].map(fix_text), "label": "smishing",
                         "source": "smishtank"})


def load_nus() -> pd.DataFrame:
    xml = next((RAW / "nus").glob("smsCorpus_en_*.xml"))
    root = ET.parse(xml).getroot()
    texts = [(m.findtext("text") or "") for m in root.findall("message")]
    return pd.DataFrame({"text": texts, "label": "ham", "source": "nus"})


LOADERS = {"uci": load_uci, "mishra": load_mishra, "smishtank": load_smishtank, "nus": load_nus}


# ----------------------------------------------------------------------------- normalleştirme
def norm_key(s: str) -> str:
    s = unicodedata.normalize("NFKC", s).lower()
    s = re.sub(r"[^\w\s]", " ", s)
    return " ".join(s.split())


def shingles(s: str, k: int = 5) -> set[str]:
    s = norm_key(s)
    return {s[i:i + k] for i in range(max(1, len(s) - k + 1))}


# ----------------------------------------------------------------------------- temizlik
def resolve(labels: set[str]) -> str | None:
    """Aynı mesajın etiketleri: ham ile spam/smishing çelişirse None (mesaj atılır);
    spam ve smishing birlikteyse daha özgül olan smishing seçilir."""
    if "ham" in labels and len(labels) > 1:
        return None
    return max(labels, key=LABEL_RANK.get)


def near_dup_clusters(df: pd.DataFrame) -> pd.Series:
    """MinHash LSH ile yakın tekrar kümeleri; her satıra bir küme kimliği döndürür."""
    lsh = MinHashLSH(threshold=JACCARD, num_perm=NUM_PERM)
    mhs = []
    for i, t in enumerate(df["text"]):
        m = MinHash(num_perm=NUM_PERM, seed=SEED)
        for sh in shingles(t):
            m.update(sh.encode("utf-8"))
        mhs.append(m)
        lsh.insert(str(i), m)
    parent = list(range(len(df)))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for i, m in enumerate(mhs):
        for j in lsh.query(m):
            j = int(j)
            if j != i:
                ri, rj = find(i), find(j)
                if ri != rj:
                    parent[max(ri, rj)] = min(ri, rj)
    return pd.Series([find(i) for i in range(len(df))], index=df.index)


def build() -> dict:
    stats: dict = {}
    parts = []
    for name, fn in LOADERS.items():
        d = fn()
        stats[f"yüklenen_{name}"] = len(d)
        stats[f"yüklenen_{name}_etiket"] = d["label"].value_counts().to_dict()
        parts.append(d)
    df = pd.concat(parts, ignore_index=True)
    stats["birleşik_toplam"] = len(df)

    # HTML kodlarını çöz (UCI ve Mishra'da "&amp;", "&lt;" gibi; NUS'ta düz karakter)
    escaped = df["text"].astype(str).str.contains(r"&(?:amp|lt|gt|quot|#\d+);", regex=True)
    stats["html_kodu_çözülen"] = int(escaped.sum())
    df["text"] = df["text"].astype(str).map(html.unescape).str.strip()
    empty = df["text"].str.len() == 0
    stats["ayıklanan_boş"] = int(empty.sum())
    df = df[~empty].copy()
    df["labels"] = df["label"].map(lambda x: {x})
    df["sources"] = df["source"].map(lambda x: {x})
    df["norm"] = df["text"].map(norm_key)

    # 1) birebir aynı metin
    df = _collapse_exact(df, stats)
    # 2) normalleştirilmiş metin aynı
    df = _collapse_on(df, "norm", stats, "ayıklanan_normalleştirilmiş_tekrar")
    # 3) yakın tekrar (MinHash)
    df = df.reset_index(drop=True)
    df["cluster"] = near_dup_clusters(df)
    examples = _near_dup_examples(df)
    df = _collapse_on(df, "cluster", stats, "ayıklanan_yakın_tekrar")

    # 4) etiket çözümü
    df["label"] = df["labels"].map(resolve)
    conflict = df["label"].isna()
    stats["ayıklanan_etiket_çelişkisi"] = int(conflict.sum())
    conflict_examples = df[conflict].head(10)[["text", "labels", "sources"]].astype(str).to_dict("records")
    df = df[~conflict].copy()
    stats["spam→smishing_çözülen"] = int(df["labels"].map(lambda s: {"spam", "smishing"} <= s).sum())

    df["source"] = df["sources"].map(lambda s: min(s, key=SOURCE_ORDER.index))
    df["sources"] = df["sources"].map(lambda s: "|".join(sorted(s, key=SOURCE_ORDER.index)))
    df = df[["text", "label", "source", "sources"]].reset_index(drop=True)
    stats["son_toplam"] = len(df)
    stats["son_etiket"] = df["label"].value_counts().to_dict()
    stats["son_kaynak"] = df["source"].value_counts().to_dict()
    stats["kaynak_x_etiket"] = pd.crosstab(df["source"], df["label"]).to_dict()

    # 5) bölmeler (temizlikten SONRA): %70 / %10 / %20, etikete göre tabakalı
    tr, te = train_test_split(df, test_size=0.20, stratify=df["label"], random_state=SEED)
    tr, va = train_test_split(tr, test_size=0.125, stratify=tr["label"], random_state=SEED)
    OUT.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT / "pool_all.csv", index=False)
    for n, p in [("train", tr), ("val", va), ("test", te)]:
        p.to_csv(OUT / f"{n}.csv", index=False)
        stats[f"{n}_etiket"] = p["label"].value_counts().to_dict()
    (OUT / "stats.json").write_text(json.dumps(stats, indent=2, ensure_ascii=False), encoding="utf-8")
    (OUT / "near_dup_examples.json").write_text(json.dumps(examples, indent=2, ensure_ascii=False), encoding="utf-8")
    (OUT / "label_conflict_examples.json").write_text(json.dumps(conflict_examples, indent=2, ensure_ascii=False), encoding="utf-8")
    return stats


def _merge(group: pd.DataFrame) -> dict:
    g = group.assign(_r=group["source"].map(SOURCE_ORDER.index)).sort_values("_r")
    return {"text": g["text"].iloc[0], "source": g["source"].iloc[0], "norm": g["norm"].iloc[0],
            "labels": set().union(*g["labels"]), "sources": set().union(*g["sources"])}


def _collapse_on(df: pd.DataFrame, key: str, stats: dict, step: str) -> pd.DataFrame:
    before = len(df)
    out = pd.DataFrame([_merge(g) for _, g in df.groupby(key, sort=False)])
    stats[step] = before - len(out)
    return out


def _collapse_exact(df: pd.DataFrame, stats: dict) -> pd.DataFrame:
    return _collapse_on(df, "text", stats, "ayıklanan_birebir_tekrar")


def _near_dup_examples(df: pd.DataFrame, n: int = 15) -> list:
    sizes = df["cluster"].value_counts()
    multi = sizes[sizes > 1].index[:n]
    return [df.loc[df["cluster"] == c, "text"].head(3).tolist() for c in multi]


if __name__ == "__main__":
    print(json.dumps(build(), indent=2, ensure_ascii=False))
