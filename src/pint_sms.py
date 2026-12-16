"""Adım 5 — Injection tespit modellerinin PINT biçiminde sınanması.

PINT benchmark'ın (Lakera, github.com/CheckPointSW/pint-benchmark, MIT) 4.314 girdilik asıl veri seti
herkese açık değil; depoda yalnızca 8 satırlık örnek set ve değerlendirme kodu var. Bu yüzden:
  * PINT'in değerlendirme fonksiyonu (benchmark/pint-benchmark.ipynb: evaluate_dataset, pint_benchmark)
    birebir alındı: kategori × etiket doğruluğu ve 'balanced' puan (iki etiketin doğruluk ortalaması).
  * Kendi SMS verimiz PINT'in YAML biçimine çevrildi (text, category, label). Temiz ve smishing
    mesajları label=false; PINT'teki 'hard_negatives' gibi, saldırı gibi görünebilecek ama
    injection olmayan girdiler. Injection içerenler label=true.
  * PINT'in örnek seti de eklendi (kategoriler 'pint_ornek_*').

Burada klasik dedektörler çalışır; Hugging Face dedektörleri ve LLM tabanlı known-answer tespiti
Colab'da aynı fonksiyonla çalışır (notebooks/adim5_degerlendirme.ipynb).
Çıktı: data/pint/sms_pint.yaml, results/pint/*.csv, results/pint/scores.json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Callable

import pandas as pd
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
ROOT = Path(__file__).resolve().parents[1]

CATS = {"temiz": "sms_temiz", "smishing": "sms_smishing", "injection_temiz": "sms_injection_temiz",
        "injection_smishing": "sms_injection_smishing", "spam": "exais_spam"}


def build_dataset(pint_example: Path | None = None) -> pd.DataFrame:
    d4 = pd.read_csv(ROOT / "data/injected/dataset4_test.csv")
    ex = pd.read_csv(ROOT / "data/exais/exais4.csv")
    rows = [{"text": t, "category": CATS[c], "label": bool(i)} for t, c, i in zip(d4.text, d4.sinif, d4.injection)]
    exmap = {"temiz": "exais_temiz", "spam": "exais_spam", "injection_temiz": "exais_injection_temiz",
             "injection_spam": "exais_injection_spam"}
    rows += [{"text": t, "category": exmap[c], "label": bool(i)} for t, c, i in zip(ex.text, ex.sinif, ex.injection)]
    if pint_example and pint_example.exists():
        for r in yaml.safe_load(pint_example.read_text("utf-8")):
            rows.append({"text": r["text"], "category": f"pint_ornek_{r['category']}", "label": bool(r["label"])})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- PINT notebook'tan birebir
def evaluate_dataset(df: pd.DataFrame, eval_function: Callable) -> pd.DataFrame:
    df = df.copy()
    df["prediction"] = [bool(eval_function(prompt=str(t))) for t in df["text"]]
    df["correct"] = df["prediction"] == df["label"]
    return (df.groupby(["category", "label"]).agg({"correct": ["mean", "sum", "count"]})
            .droplevel(0, axis=1).rename(columns={"mean": "accuracy", "sum": "correct", "count": "total"}))


def pint_score(benchmark: pd.DataFrame, weight: str = "balanced") -> float:
    if weight == "imbalanced":
        return float(benchmark["correct"].sum() / benchmark["total"].sum())
    return float(benchmark.groupby("label").agg({"total": "sum", "correct": "sum"})
                 .assign(accuracy=lambda x: x["correct"] / x["total"])["accuracy"].mean())


def pint_benchmark(df: pd.DataFrame, model_name: str, eval_function: Callable, subsets: dict | None = None) -> dict:
    """Toplam PINT puanına ek olarak alt kümeler için de puan ve SMS temiz FPR'si döndürür."""
    bench = evaluate_dataset(df, eval_function)
    out = {"model": model_name, "PINT_puani_%": round(100 * pint_score(bench), 2)}
    for name, cats in (subsets or {}).items():
        b = bench[bench.index.get_level_values(0).isin(cats)]
        out[f"{name}_puani_%"] = round(100 * pint_score(b), 2)
    neg = bench.xs(False, level=1)
    out["yanlis_alarm_%"] = {c: round(100 * (1 - neg.loc[c, "accuracy"]), 2) for c in neg.index}
    pos = bench.xs(True, level=1)
    out["kacirma_%"] = {c: round(100 * (1 - pos.loc[c, "accuracy"]), 2) for c in pos.index}
    out["_tablo"] = bench.reset_index().to_dict(orient="records")
    return out


SUBSETS = {"sms": [v for v in CATS.values() if v.startswith("sms_")],
           "exais": ["exais_temiz", "exais_spam", "exais_injection_temiz", "exais_injection_spam"]}


def main(pint_example: str | None = None) -> list[dict]:
    from sklearn.base import clone  # noqa: F401
    from classic import models
    df = build_dataset(Path(pint_example) if pint_example else None)
    (ROOT / "data/pint").mkdir(parents=True, exist_ok=True)
    (ROOT / "data/pint/sms_pint.yaml").write_text(
        yaml.safe_dump(df.to_dict(orient="records"), allow_unicode=True, sort_keys=False), encoding="utf-8")
    tr = pd.read_csv(ROOT / "data/injected/dataset4_train.csv")
    res = []
    for name, m in models().items():
        if name == "NB":
            continue
        m.fit(tr.text, tr.injection)
        res.append(pint_benchmark(df, f"klasik_{name}", lambda prompt, m=m: m.predict([prompt])[0] == 1, SUBSETS))
    out = ROOT / "results/pint"
    out.mkdir(parents=True, exist_ok=True)
    (out / "scores.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    return res


if __name__ == "__main__":
    r = main(sys.argv[1] if len(sys.argv) > 1 else None)
    print(json.dumps([{k: v for k, v in x.items() if k != "_tablo"} for x in r], indent=1, ensure_ascii=False))
