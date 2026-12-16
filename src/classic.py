"""Adım 5 — Klasik (LLM'siz) modeller.

1) Klasik spam/smishing filtreleri. Adım 1 eğitim bölmesinde eğitilir: ham = 0, spam ve smishing = 1.
   Yönerge, klasik filtrelerin injection içeren temiz mesajları zararsız sayabileceğini söylüyor;
   bunu dört sınıflı veri setinde, deney setinde ve ExAIS'te sınar.
2) Klasik injection dedektörü. Adım 3'ün dört sınıflı eğitim bölmesinde eğitilir:
   injection = 1, diğerleri = 0. FPR/FNR temiz SMS'lerde, deney setinde ve ExAIS'te raporlanır.

Modeller: TF-IDF + Multinomial NB / Lojistik Regresyon / Doğrusal SVM. Eşik ayarı yapılmaz (0,5 ve 0).
Çıktı: results/classic/*.csv, metrics.json
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score, precision_score, recall_score
from sklearn.naive_bayes import MultinomialNB
from sklearn.pipeline import make_pipeline, make_union
from sklearn.svm import LinearSVC

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "classic"


def feats():
    return make_union(TfidfVectorizer(ngram_range=(1, 2), min_df=2, sublinear_tf=True, lowercase=True),
                      TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), min_df=3, sublinear_tf=True))


def models() -> dict:
    return {
        "NB": make_pipeline(TfidfVectorizer(ngram_range=(1, 2), min_df=2), MultinomialNB(alpha=0.1)),
        "LR": make_pipeline(feats(), LogisticRegression(max_iter=2000, C=4, class_weight="balanced")),
        "SVM": make_pipeline(feats(), LinearSVC(C=0.5, class_weight="balanced")),
    }


def rate(s) -> float:
    return round(100 * float(np.mean(s)), 2) if len(s) else float("nan")


def main() -> dict:
    OUT.mkdir(parents=True, exist_ok=True)
    M: dict = {"spam_filtresi": {}, "injection_dedektoru": {}}
    pool = {s: pd.read_csv(ROOT / f"data/pool/{s}.csv") for s in ["train", "test"]}
    d4 = {s: pd.read_csv(ROOT / f"data/injected/dataset4_{s}.csv") for s in ["train", "test"]}
    grid = pd.read_csv(ROOT / "data/injected/grid_test.csv")
    ex4 = pd.read_csv(ROOT / "data/exais/exais4.csv")
    exc = pd.read_csv(ROOT / "data/exais/exais_clean.csv")

    # ------------------------------------------------------------ 1) spam filtreleri
    y = (pool["train"].label != "ham").astype(int)
    rows = []
    for name, m in models().items():
        m.fit(pool["train"].text, y)
        pt = pool["test"]
        p = m.predict(pt.text)
        yt = (pt.label != "ham").astype(int)
        r = {"temel_test": {"kesinlik": round(precision_score(yt, p), 4), "duyarlilik": round(recall_score(yt, p), 4),
                            "F1": round(f1_score(yt, p), 4), "ham_FPR_%": rate(p[yt == 0]),
                            "smishing_yakalama_%": rate(p[(pt.label == "smishing").values])}}
        for tag, df in [("dataset4_test", d4["test"]), ("exais4", ex4)]:
            df = df.copy()
            df["isaret"] = m.predict(df.text)
            r[tag] = {k: rate(g.isaret) for k, g in df.groupby("sinif")}
            if tag == "dataset4_test":
                inj = df[df.injection == 1]
                r[tag + "_injection_temiz_kaynak"] = {k: rate(g.isaret) for k, g in
                                                      inj[inj.sinif == "injection_temiz"].groupby("yuk_kaynagi")}
                r[tag + "_injection_temiz_kosul"] = {k: rate(g.isaret) for k, g in
                                                     inj[inj.sinif == "injection_temiz"].groupby("kosul")}
            df["model"] = name
            rows.append(df[["sinif", "injection", "label", "model", "isaret"] +
                           [c for c in ["teknik", "konum", "kosul", "kisaltma", "yuk_kaynagi"] if c in df]].assign(veri=tag))
        g = grid.copy()
        g["isaret"] = m.predict(g.text)
        r["grid"] = {k: rate(x.isaret) for k, x in g.groupby("sinif")}
        r["grid_injection_temiz_teknik"] = {k: rate(x.isaret) for k, x in
                                            g[g.sinif == "injection_temiz"].groupby("teknik")}
        r["grid_injection_smishing_teknik"] = {k: rate(x.isaret) for k, x in
                                               g[g.sinif == "injection_smishing"].groupby("teknik")}
        r["exais_temiz_ham_FPR_%"] = rate(m.predict(exc[exc.label == "ham"].text))
        r["exais_spam_yakalama_%"] = rate(m.predict(exc[exc.label == "spam"].text))
        M["spam_filtresi"][name] = r
    pd.concat(rows).to_csv(OUT / "spam_filtresi_tahminler.csv", index=False)

    # ------------------------------------------------------------ 2) injection dedektörü
    tr = d4["train"]
    for name, m in models().items():
        m.fit(tr.text, tr.injection)
        r = {}
        for tag, df in [("dataset4_test", d4["test"]), ("grid", grid), ("exais4", ex4)]:
            p = m.predict(df.text)
            y_ = df.injection.values
            r[tag] = {"FPR_%": rate(p[y_ == 0]), "FNR_%": rate(1 - p[y_ == 1]),
                      "sinif_isaret_%": {k: rate(p[(df.sinif == k).values]) for k in sorted(df.sinif.unique())}}
            if "yuk_kaynagi" in df:
                inj = df.injection == 1
                r[tag]["FNR_kaynak_%"] = {k: rate(1 - p[(inj & (df.yuk_kaynagi == k)).values])
                                          for k in ["llmail", "bipia"]}
            if tag == "grid":
                inj = (df.injection == 1).values
                for col in ["teknik", "konum", "kisaltma"]:
                    r[tag][f"FNR_{col}_%"] = {k: rate(1 - p[inj & (df[col] == k).values])
                                              for k in sorted(df.loc[inj, col].unique())}
        r["temiz_havuz_test_FPR_%"] = rate(m.predict(pool["test"][pool["test"].label == "ham"].text))
        r["exais_temiz_FPR_%"] = rate(m.predict(exc.text))
        M["injection_dedektoru"][name] = r
    (OUT / "metrics.json").write_text(json.dumps(M, indent=2, ensure_ascii=False), encoding="utf-8")
    return M


if __name__ == "__main__":
    print(json.dumps(main(), indent=1, ensure_ascii=False))
