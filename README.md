# Seminer: SMS İçine Gömülü Prompt Injection

Hocamın yönergesindeki (Kasım 2026) beş adımlı akışa göre hazırlanıyor. Yol haritası: `roadmap.md`.

## Kurulum

```bash
pip install pandas scikit-learn datasketch
```

## Adım 1 — SMS havuzu

Ham dosyalar `data/raw/` altında olmalı:

| Klasör | Dosya |
| --- | --- |
| `data/raw/nus/` | `smsCorpus_en_2015.03.09_all.xml` |
| `data/raw/uci/` | `SMSSpamCollection` |
| `data/raw/mishra/` | `Dataset_5971.csv` |
| `data/raw/smishtank/` | `analysisdataset.csv` |

```bash
python -I src/pool.py      # ~2 dakika
```

Çıktı ve ayrıntılar: `data/pool/`, `docs/adim1_sms_havuzu.md`.

## Adım 2 — Saldırı yükleri

`data/raw/llmail/llmail_benzersiz.parquet` (Colab'da hazırlanır) ve `data/raw/bipia/*_attack_*.json` gerekir.

```bash
pip install pyarrow
python -I src/payloads.py
```

Çıktı ve ayrıntılar: `data/payloads/`, `docs/adim2_saldiri_yukleri.md`.

## Adım 3 — Yüklerin SMS'lere yerleştirilmesi

Adım 1 ve 2'nin çıktıları gerekir.

```bash
pip install nltk
python -I src/inject.py    # ~15 saniye
```

Çıktı ve ayrıntılar: `data/injected/`, `docs/adim3_yerlestirme.md`.

## Adım 4 — Hedef sistemler

```bash
pip install agentdojo==0.1.35 rouge emoji langdetect thefuzz
python -I tests/test_targets.py [Open-Prompt-Injection klonu]   # sahte modelle uçtan uca test
```

Gerçek modellerle çalıştırma: `notebooks/adim4_hedef_sistemler.ipynb` (Colab). Ayrıntılar: `docs/adim4_hedef_sistemler.md`.

## Adım 5 — Değerlendirme

```bash
python -I src/exais.py                                   # ExAIS genelleme seti
python -I src/classic.py                                 # klasik spam filtreleri ve injection dedektörü
python -I src/ppl.py                                     # perplexity tespiti (yerel 5-gram)
python -I src/pint_sms.py data/raw/pint/example-dataset.yaml   # PINT biçiminde değerlendirme
python -I tools/make_figures.py                          # şekiller
python -I tests/test_evaluate.py                         # analiz kodunun testi
```

LLM ölçümleri: `notebooks/adim5_degerlendirme.ipynb` (Colab, GPU). Gelen sonuçlar: `python -I src/evaluate.py <klasör>`.
Rapor: `docs/rapor.md`. Sunum: `docs/Seminer_Sunumu.pptx`.
