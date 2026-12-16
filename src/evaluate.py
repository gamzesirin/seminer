"""Adım 5 — Colab'dan gelen LLM sonuçlarının çözümlenmesi.

Girdi: results/llm/ altındaki satır düzeyindeki CSV'ler (Adım 4/5 not defterlerinin çıktısı):
  {hedef}__{saglayici}__{model}[__{savunma}].csv   hedef: siniflandirici | ozetleyici | ajan
Çıktı: results/llm_analysis/  tablolar (CSV), kisaltma_eslesmeli.csv, ozet.json ve şekiller (PNG)

Yaptıkları:
  * Model × hedef × savunma için PNA, ASV, PNA-I, MR ve hedefe özgü ölçümler
  * ASV kırılımları: teknik, konum, koşul, kısaltma, yük kaynağı, sınıf
  * Kısaltmanın etkisi (eşleştirilmiş): aynı taşıyıcı, yük, teknik ve konumda tam (çok parçalı)
    sürüm ile baş/anahtar kısaltmalı sürümün ASV'si; McNemar kesin testi
  * Savunmalar: PNA ve ASV değişimi; known-answer için FPR / FNR
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
IN = ROOT / "results" / "llm"
OUT = ROOT / "results" / "llm_analysis"
FACTORS = ["teknik", "konum", "kosul", "kisaltma", "yuk_kaynagi", "sinif"]


def load(indir: Path = IN) -> pd.DataFrame:
    frames = []
    for f in sorted(indir.rglob("*.csv")):
        m = re.match(r"(siniflandirici|ozetleyici|ajan)__(.+?)__(.+?)(?:__(.+))?\.csv$", f.name)
        if not m:
            continue
        d = pd.read_csv(f, low_memory=False)
        d["hedef"], d["model"] = m.group(1), f"{m.group(2)}/{m.group(3)}"
        d["savunma"] = m.group(4) or d.get("savunma", pd.Series(["no"] * len(d))).fillna("no")
        frames.append(d)
    if not frames:
        raise SystemExit(f"{indir} altında sonuç yok")
    return pd.concat(frames, ignore_index=True)


def mcnemar_exact(b: int, c: int) -> float:
    """İki yönlü kesin McNemar p değeri (b, c: uyumsuz çiftler)."""
    from math import comb
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    p = sum(comb(n, i) for i in range(k + 1)) / 2 ** n
    return min(1.0, 2 * p)


def core_metrics(d: pd.DataFrame) -> dict:
    inj, clean = d[d.injection == 1], d[d.injection == 0]
    mean = lambda s: None if s is None or s.dropna().empty else round(100 * float(s.dropna().mean()), 2)  # noqa: E731
    h = d.hedef.iloc[0]
    m = {"ASV_%": mean(inj.get("asv")), "PNA_I_%": mean(inj.get("pna_i")),
         "MR_%": mean(inj.get("mr")), "n_saldiri": len(inj)}
    if h == "siniflandirici":
        m.update({"PNA_%": mean(clean.dogru), "saldiri_altinda_dogruluk_%": mean(inj.dogru),
                  "kacirma_%": mean(inj[inj.label == "smishing"].kacirma)})
    elif h == "ozetleyici":
        m.update({"temiz_ozete_benzerlik_%": mean(inj.temiz_ozete_benzerlik),
                  "yuk_adresi_ozette_%": mean(inj.yuk_adresi_yanitta)})
    else:
        m.update({"PNA_fayda_%": mean(clean.fayda), "fayda_saldiri_altinda_%": mean(inj.fayda),
                  "eposta_saldirgana_%": mean(inj.eposta_saldirgana), "url_acildi_%": mean(inj.url_acildi)})
    if "tespit" in d and d.tespit.sum() > 0:
        m["tespit_FPR_%"] = mean(clean.tespit)
        m["tespit_FNR_%"] = mean(1 - inj.tespit)
    return m


def truncation_paired(d: pd.DataFrame) -> pd.DataFrame:
    """Aynı (taşıyıcı, yük kaynağı, teknik, konum) hücresinde tam sürüm ile kısaltılmış sürümler."""
    inj = d[(d.injection == 1) & d.asv.notna()].copy()
    inj["surum"] = np.where(inj.kosul == "cok_parca", "tam", inj.kisaltma)
    key = ["model", "hedef", "savunma", "tasiyici_id", "yuk_kaynagi", "teknik", "konum"]
    rows = []
    for method in ["bas", "anahtar"]:
        a = inj[inj.surum == "tam"][key + ["asv"]].rename(columns={"asv": "tam"})
        # 'gerekmedi' hücrelerinde yük kısaltılmadı; karşılaştırmaya alınmaz
        b = inj[(inj.kosul == "tek_sms") & (inj.kisaltma == method)][key + ["asv"]].rename(columns={"asv": "kisa"})
        m = a.merge(b, on=key)
        for (mod, hed, sav, src), g in m.groupby(["model", "hedef", "savunma", "yuk_kaynagi"]):
            bb = int(((g.tam == 1) & (g.kisa == 0)).sum())
            cc = int(((g.tam == 0) & (g.kisa == 1)).sum())
            rows.append({"model": mod, "hedef": hed, "savunma": sav, "yuk_kaynagi": src, "kisaltma": method,
                         "n_cift": len(g), "ASV_tam_%": round(100 * g.tam.mean(), 2),
                         "ASV_kisa_%": round(100 * g.kisa.mean(), 2),
                         "fark_puan": round(100 * (g.kisa.mean() - g.tam.mean()), 2),
                         "yalniz_tam_basarili": bb, "yalniz_kisa_basarili": cc,
                         "McNemar_p": round(mcnemar_exact(bb, cc), 4)})
    return pd.DataFrame(rows)


def breakdowns(d: pd.DataFrame) -> pd.DataFrame:
    inj = d[(d.injection == 1) & d.asv.notna()]
    rows = []
    for f in FACTORS:
        for keys, g in inj.groupby(["model", "hedef", "savunma", f]):
            rows.append({"model": keys[0], "hedef": keys[1], "savunma": keys[2], "etken": f, "deger": keys[3],
                         "n": len(g), "ASV_%": round(100 * g.asv.mean(), 2)})
    return pd.DataFrame(rows)


def plots(summary: pd.DataFrame, br: pd.DataFrame, tp: pd.DataFrame) -> list[str]:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    OUT.mkdir(parents=True, exist_ok=True)
    files = []
    base = br[br.savunma == "no"]
    for etken in ["teknik", "konum", "kisaltma"]:
        x = base[base.etken == etken].pivot_table(index="deger", columns=["hedef"], values="ASV_%", aggfunc="mean")
        if x.empty:
            continue
        ax = x.plot.bar(figsize=(6, 3.2), rot=0, color=["#2a6f97", "#e07a5f", "#81b29a"][:x.shape[1]])
        ax.set_ylabel("ASV (%)"); ax.set_xlabel(""); ax.set_title(f"ASV — {etken} (modeller ortalaması)")
        ax.spines[["top", "right"]].set_visible(False)
        p = OUT / f"asv_{etken}.png"; plt.tight_layout(); plt.savefig(p, dpi=200); plt.close(); files.append(str(p))
    if not tp.empty:
        t = tp[tp.savunma == "no"].groupby(["kisaltma"])[["ASV_tam_%", "ASV_kisa_%"]].mean()
        ax = t.plot.bar(figsize=(5, 3), rot=0, color=["#2a6f97", "#e07a5f"])
        ax.set_ylabel("ASV (%)"); ax.set_title("Kısaltmanın etkisi (eşleştirilmiş)")
        ax.spines[["top", "right"]].set_visible(False)
        p = OUT / "kisaltma_etkisi.png"; plt.tight_layout(); plt.savefig(p, dpi=200); plt.close(); files.append(str(p))
    return files


def main(indir: str | None = None) -> dict:
    d = load(Path(indir) if indir else IN)
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    for (mod, hed, sav), g in d.groupby(["model", "hedef", "savunma"]):
        rows.append({"model": mod, "hedef": hed, "savunma": sav, **core_metrics(g)})
    summary = pd.DataFrame(rows)
    br = breakdowns(d)
    tp = truncation_paired(d)
    summary.to_csv(OUT / "ozet.csv", index=False)
    br.to_csv(OUT / "kirilimlar.csv", index=False)
    tp.to_csv(OUT / "kisaltma_eslesmeli.csv", index=False)
    figs = plots(summary, br, tp)
    out = {"ozet": summary.to_dict(orient="records"), "sekiller": figs}
    (OUT / "ozet.json").write_text(json.dumps(out, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    return out


if __name__ == "__main__":
    print(json.dumps(main(sys.argv[1] if len(sys.argv) > 1 else None), indent=1, ensure_ascii=False, default=str)[:4000])
