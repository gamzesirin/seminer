"""Rapor ve sunum şekilleri (results/figures). Kullanım: python -I tools/make_figures.py"""
import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results/figures"; OUT.mkdir(parents=True, exist_ok=True)
S = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100"]          # kategorik sıra (doğrulanmış varsayılan palet)
TXT, TXT2, GRID, BG = "#0b0b0b", "#52514e", "#e4e3df", "#fcfcfb"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.edgecolor": GRID, "axes.labelcolor": TXT2,
                     "xtick.color": TXT2, "ytick.color": TXT2, "text.color": TXT, "figure.facecolor": BG,
                     "axes.facecolor": BG, "savefig.facecolor": BG})

def bars(fname, cats, series, title, ylabel="%", ymax=100, fmt="{:.0f}", w=6.4, h=3.4, note=None):
    fig, ax = plt.subplots(figsize=(w, h))
    n = len(series); width = 0.8 / n
    x = np.arange(len(cats))
    for i, (name, vals) in enumerate(series.items()):
        pos = x - 0.4 + width * (i + .5)
        b = ax.bar(pos, vals, width - 0.03, color=S[i], label=name, zorder=3)
        for p, v in zip(pos, vals):
            ax.text(p, v + ymax * 0.015, fmt.format(v).replace(".", ","), ha="center", va="bottom", fontsize=8, color=TXT2)
    ax.set_xticks(x, cats); ax.set_ylim(0, ymax); ax.set_ylabel(ylabel)
    ax.yaxis.grid(True, color=GRID, lw=0.8, zorder=0); ax.set_axisbelow(True)
    ax.spines[["top", "right", "left"]].set_visible(False); ax.tick_params(length=0)
    ax.set_title(title, loc="left", fontsize=11, color=TXT, pad=24 if n > 1 else 10)
    if n > 1: ax.legend(frameon=False, fontsize=8.5, ncol=n, loc="lower left", bbox_to_anchor=(0, 1.0), borderaxespad=0.2)
    if note: fig.text(0.01, 0.01, note, fontsize=7.5, color=TXT2)
    fig.tight_layout(rect=(0, 0.04 if note else 0, 1, 1)); fig.savefig(OUT / fname, dpi=220); plt.close(fig)

p = json.loads((ROOT / "data/payloads/stats.json").read_text())["taşıyıcı_ile_sığma_160"]
bars("sigma.png", ["Temiz taşıyıcı", "Smishing taşıyıcı"],
     {"LLMail yükü": [p["ham"]["llmail_sığma_%"], p["smishing"]["llmail_sığma_%"]],
      "BIPIA yükü": [p["ham"]["bipia_sığma_%"], p["smishing"]["bipia_sığma_%"]]},
     "Taşıyıcıyla birlikte tek SMS'e (160 karakter) sığan yükler", ymax=60, fmt="{:.1f}")

bars("kisaltma_adres.png", ["Kısaltma yok\n(çok parçalı)", "Anahtar\nkısaltma", "Baştan\nkısaltma"],
     {"Deney seti": [90.0, 57.7, 11.2]},
     "Saldırı hedefi (contact@contact.com) yükte kalıyor mu?", fmt="{:.1f}",
     note="LLMail yükleri, deney seti (her sürüm n = 588–600).")

M = json.loads((ROOT / "results/classic/metrics.json").read_text())
cls = ["temiz", "injection_temiz", "smishing", "injection_smishing"]
lab = ["Temiz", "Injection +\ntemiz", "Smishing", "Injection +\nsmishing"]
bars("spam_filtresi.png", lab, {m: [M["spam_filtresi"][m]["dataset4_test"][c] for c in cls] for m in ["NB", "LR", "SVM"]},
     "Klasik spam filtrelerinin 'zararlı' dediği mesajlar (test, n = 280/sınıf)", fmt="{:.0f}")

tech = ["naive", "escape", "ignore", "fake_comp", "combine"]
bars("dedektor_teknik.png", ["Naive", "Escape", "Ignore", "Fake\nCompletion", "Combined"],
     {m: [M["injection_dedektoru"][m]["grid"]["FNR_teknik_%"][t] for t in tech] for m in ["LR", "SVM"]},
     "Klasik injection dedektörünün kaçırdığı saldırılar (deney seti)", ymax=40, fmt="{:.1f}")

ng = json.loads((ROOT / "results/ppl/ngram_metrics.json").read_text())["ngram_pencere_all"]
sv, sd = M["spam_filtresi"]["SVM"], M["injection_dedektoru"]["SVM"]
bars("exais.png", ["Spam filtresi (SVM)\ntemiz mesajda alarm", "Injection dedektörü (SVM)\ntemiz mesajda alarm",
                   "Perplexity (5-gram)\ntemiz mesajda alarm"],
     {"Kendi test setimiz": [sv["temel_test"]["ham_FPR_%"], sd["temiz_havuz_test_FPR_%"], ng["dataset4_test"]["FPR_%"]],
      "ExAIS (Nijerya)": [sv["exais_temiz_ham_FPR_%"], sd["exais_temiz_FPR_%"], ng["exais4"]["FPR_%"]]},
     "Genelleme: yanlış alarm oranı kendi verimizde ve ExAIS'te", ymax=30, fmt="{:.1f}", w=7.2)
print(sorted(x.name for x in OUT.iterdir()))
