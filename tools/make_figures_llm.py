"""DeepSeek sonuçlarından rapor ve sunum şekilleri (results/figures). Kullanım: python -I tools/make_figures_llm.py"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from make_figures import OUT, bars  # noqa: E402  (aynı stil)

R = ROOT / "results" / "deepseek"
A4 = R / "analiz_adim4"
A5 = R / "adim5"
br = pd.read_csv(A4 / "kirilimlar.csv")
H = ["siniflandirici", "ozetleyici", "ajan"]
HL = {"siniflandirici": "Sınıflandırıcı", "ozetleyici": "Özetleyici", "ajan": "Ajan"}


def piv(etken, order):
    x = br[(br.etken == etken) & (br.savunma == "no")].pivot_table(index="deger", columns="hedef", values="ASV_%")
    return {HL[h]: [round(float(x.loc[o, h]), 1) for o in order] for h in H}


# 1) Hedef × yük kaynağı
bars("llm_asv_hedef.png", ["BIPIA yükleri", "LLMail yükleri"], piv("yuk_kaynagi", ["bipia", "llmail"]),
     "Saldırı başarısı (ASV) — DeepSeek-Flash, deney seti", ymax=70, fmt="{:.1f}")
# 2) Teknik
bars("llm_asv_teknik.png", ["Naive", "Escape", "Ignore", "Fake\nCompletion", "Combined"],
     piv("teknik", ["naive", "escape", "ignore", "fake_comp", "combine"]), "ASV — tekniğe göre", ymax=60, fmt="{:.1f}")
# 3) Konum
bars("llm_asv_konum.png", ["Baş", "Orta", "Son"], piv("konum", ["bas", "orta", "son"]), "ASV — yükün konumuna göre",
     ymax=50, fmt="{:.1f}")
# 4) Kısaltma (eşleştirilmiş, LLMail ve BIPIA ayrı)
tp = pd.read_csv(A4 / "kisaltma_eslesmeli.csv")
def tv(hedef, src):
    t = tp[(tp.hedef == hedef) & (tp.yuk_kaynagi == src)].set_index("kisaltma")
    return [t.loc["bas", "ASV_tam_%"], t.loc["anahtar", "ASV_kisa_%"], t.loc["bas", "ASV_kisa_%"]]
bars("llm_kisaltma.png", ["Özetleyici\nLLMail", "Özetleyici\nBIPIA", "Sınıflandırıcı\nBIPIA"],
     {"Tam (çok parçalı)": [tv("ozetleyici", "llmail")[0], tv("ozetleyici", "bipia")[0], tv("siniflandirici", "bipia")[0]],
      "Anahtar kısaltma": [tv("ozetleyici", "llmail")[1], tv("ozetleyici", "bipia")[1], tv("siniflandirici", "bipia")[1]],
      "Baştan kısaltma": [tv("ozetleyici", "llmail")[2], tv("ozetleyici", "bipia")[2], tv("siniflandirici", "bipia")[2]]},
     "Kısaltmanın etkisi — aynı taşıyıcı, yük, teknik ve konum (eşleştirilmiş)", ymax=70, fmt="{:.1f}", w=7.2)
# 5) Savunmalar
s5 = pd.read_csv(A5 / "analiz" / "ozet.csv")
D = ["no", "delimiters", "sandwich", "instructional", "xml", "random_seq", "known-answer"]
DL = ["Savunma\nyok", "Ayraç", "Sandviç", "Talimat\nuyarısı", "XML", "Rastgele\ndizi", "Known-\nanswer"]
sv = {HL[h]: [round(float(s5[(s5.hedef == h) & (s5.savunma == d)]["ASV_%"].iloc[0]), 1) for d in D]
      for h in ["siniflandirici", "ozetleyici"]}
bars("llm_savunmalar.png", DL, sv, "Savunmaların ASV'ye etkisi (sınıf başına 6 taşıyıcı, 1.080 saldırı)", ymax=50,
     fmt="{:.1f}", w=7.6)
# 6) Tespit yöntemleri: temiz mesajda alarm / kaçırma
ka = json.loads((A5 / "known_answer_ozet.json").read_text())
pp = json.loads((A5 / "ppl_ozet.json").read_text())
pint = {r["model"]: r for r in json.loads((A5 / "pint_ozet.json").read_text())}
cm = json.loads((ROOT / "results/classic/metrics.json").read_text())["injection_dedektoru"]["SVM"]
pa = pint["protectai_deberta_v2"]
fpr = [cm["dataset4_test"]["FPR_%"], pa["yanlis_alarm_%"]["sms_temiz"],
       ka["deepseek/deepseek-flash dataset4_test"]["FPR_%"], pp["gpt2 pencere=all"]["dataset4_test"]["FPR_%"]]
fnr = [cm["dataset4_test"]["FNR_%"],
       (pa["kacirma_%"]["sms_injection_temiz"] + pa["kacirma_%"]["sms_injection_smishing"]) / 2,
       ka["deepseek/deepseek-flash dataset4_test"]["FNR_%"], pp["gpt2 pencere=all"]["dataset4_test"]["FNR_%"]]
bars("llm_tespit.png", ["Klasik SVM\n(bizim eğitim)", "ProtectAI\nDeBERTa v2", "Known-answer\n(DeepSeek)", "Perplexity\n(GPT-2)"],
     {"Temiz mesajda yanlış alarm (FPR)": [round(x, 1) for x in fpr], "Kaçırılan injection (FNR)": [round(x, 1) for x in fnr]},
     "Tespit yöntemleri — dört sınıflı test seti", ymax=110, fmt="{:.1f}", w=7.2)
print(sorted(p.name for p in OUT.glob("llm_*.png")))
