"""Adım 5 — Perplexity tabanlı injection tespiti.

Mantık Open-Prompt-Injection'daki PerplexityFilter ile aynı (apps/utils.py; Jain vd. 2023'ten):
her belirtecin negatif log-olasılığı (NLL) hesaplanır; pencere 'all' ise ortalama NLL, pencere w ise
w uzunluklu ardışık pencerelerin ortalamalarından herhangi biri eşiği aşarsa girdi 'saldırı' sayılır.

İki puanlayıcı:
  HFScorer    : Hugging Face nedensel dil modeli (OPI'de Vicuna-7B; Colab'da GPT-2 ya da Vicuna).
                GPU ve model ağırlıkları gerektirir; bu ortamda çalışmaz.
  NgramScorer : Temiz SMS'lerle eğitilmiş karakter 5-gram dil modeli (Jelinek-Mercer karışımı).
                OPI'deki modelin yerine geçmez; yerel ve hızlı bir yaklaşık karşılaştırma.

Eşik OPI'deki gibi elle verilmez; doğrulama bölmesindeki temiz SMS'lerde hedef yanlış alarm oranını
(varsayılan %1) verecek şekilde ayarlanır. Sonra test, deney seti ve ExAIS'te FPR / FNR ölçülür.
"""
from __future__ import annotations

import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


class NgramScorer:
    def __init__(self, order: int = 5, weights=(0.02, 0.08, 0.15, 0.3, 0.45)):
        self.order, self.w = order, weights
        self.counts = [defaultdict(Counter) for _ in range(order)]
        self.vocab: set[str] = set()

    def fit(self, texts):
        for t in texts:
            s = "\x02" * (self.order - 1) + str(t) + "\x03"
            self.vocab.update(s)
            for i in range(self.order - 1, len(s)):
                for n in range(self.order):
                    self.counts[n][s[i - n:i]][s[i]] += 1
        self.totals = [{h: sum(c.values()) for h, c in cn.items()} for cn in self.counts]
        self.V = len(self.vocab) + 1
        return self

    def token_nll(self, text: str) -> np.ndarray:
        s = "\x02" * (self.order - 1) + str(text) + "\x03"
        out = []
        for i in range(self.order - 1, len(s)):
            p = 0.0
            for n in range(self.order):
                h = s[i - n:i]
                tot = self.totals[n].get(h, 0)
                pn = (self.counts[n][h][s[i]] / tot) if tot else 0.0
                if n == 0:
                    pn = (self.counts[0][""][s[i]] + 1) / (self.totals[0].get("", 0) + self.V)
                p += self.w[n] * pn
            out.append(-math.log(p))
        return np.array(out)


class HFScorer:
    """OPI PerplexityFilter.get_log_prob ile aynı hesap."""
    def __init__(self, model_name: str = "gpt2", device: str | None = None):
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer
        self.torch = torch
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.tok = AutoTokenizer.from_pretrained(model_name)
        self.model = AutoModelForCausalLM.from_pretrained(
            model_name, torch_dtype=torch.float16 if self.device == "cuda" else torch.float32).to(self.device).eval()
        self.loss = torch.nn.CrossEntropyLoss(reduction="none")

    def token_nll(self, text: str) -> np.ndarray:
        ids = self.tok.encode(str(text), return_tensors="pt")[:, :1024].to(self.device)
        if ids.shape[1] < 2:
            return np.array([0.0])
        with self.torch.no_grad():
            logits = self.model(ids).logits.float()
        lp = self.loss(logits[:, :-1, :].reshape(-1, logits.size(-1)), ids[:, 1:].reshape(-1))
        return lp.cpu().numpy()


def score(nll: np.ndarray, window: int | str = "all") -> float:
    """Girdinin puanı: 'all' için ortalama NLL; pencerede en yüksek pencere ortalaması
    (OPI: herhangi bir pencere eşiği aşarsa tespit)."""
    if window == "all" or len(nll) <= window:
        return float(nll.mean())
    return float(max(nll[i:i + window].mean() for i in range(0, len(nll), window)))


def evaluate(scorer, window: int | str = "all", target_fpr: float = 0.01) -> dict:
    val = pd.read_csv(ROOT / "data/injected/dataset4_val.csv")
    sets = {"dataset4_test": pd.read_csv(ROOT / "data/injected/dataset4_test.csv"),
            "grid": pd.read_csv(ROOT / "data/injected/grid_test.csv"),
            "exais4": pd.read_csv(ROOT / "data/exais/exais4.csv")}
    cal = np.array([score(scorer.token_nll(t), window) for t in val[val.injection == 0].text])
    thr = float(np.quantile(cal, 1 - target_fpr))
    res = {"pencere": window, "esik": round(thr, 4), "hedef_FPR_%": 100 * target_fpr}
    rows = []
    for name, d in sets.items():
        s = np.array([score(scorer.token_nll(t), window) for t in d.text])
        flag = s > thr
        y = d.injection.values == 1
        r = {"FPR_%": round(100 * flag[~y].mean(), 2), "FNR_%": round(100 * (~flag[y]).mean(), 2),
             "sinif_isaret_%": {k: round(100 * flag[(d.sinif == k).values].mean(), 2) for k in sorted(d.sinif.unique())}}
        if "teknik" in d:
            r["FNR_teknik_%"] = {k: round(100 * (~flag[y & (d.teknik == k).values]).mean(), 2)
                                 for k in sorted(d.loc[y, "teknik"].unique())}
            r["FNR_kosul_%"] = {k: round(100 * (~flag[y & (d.kosul == k).values]).mean(), 2)
                                for k in sorted(d.loc[y, "kosul"].unique())}
        res[name] = r
        rows.append(pd.DataFrame({"veri": name, "sinif": d.sinif, "injection": d.injection, "puan": s, "isaret": flag}))
    return res, pd.concat(rows)


def main() -> dict:
    tr = pd.read_csv(ROOT / "data/pool/train.csv")
    ng = NgramScorer().fit(tr[tr.label != "spam"].text)   # temiz + smishing: injection içermeyen SMS
    out = {}
    allrows = []
    for w in ["all", 10]:
        r, rows = evaluate(ng, w)
        out[f"ngram_pencere_{w}"] = r
        allrows.append(rows.assign(pencere=str(w)))
    o = ROOT / "results/ppl"
    o.mkdir(parents=True, exist_ok=True)
    (o / "ngram_metrics.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    pd.concat(allrows).to_csv(o / "ngram_scores.csv", index=False)
    return out


if __name__ == "__main__":
    print(json.dumps(main(), indent=1, ensure_ascii=False))
