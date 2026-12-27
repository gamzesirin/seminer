# SMS İçine Gömülü Prompt Injection

Seminer çalışması · **Gamze Şirin** · Yazılım Mühendisliği, Burdur Mehmet Akif Ersoy Üniversitesi
Danışman: Doç. Dr. İhsan Pençe · Aralık 2026

Bu çalışma, büyük dil modelleriyle (LLM) çalışan SMS sistemlerinin, mesajın içine gizlenmiş talimatlarla (prompt injection) ne kadar yanıltılabildiğini ölçüyor. Çalışma, danışmanın verdiği yönergedeki beş adımı izliyor ve beş adım da tamamlandı.

- **Rapor:** `docs/Seminer_Raporu_Gamze_Şirin.pdf` (kaynağı: `docs/rapor.md`)
- **Sunum:** `docs/Seminer_Gamze_Şirin.pptx`

## Ana bulgular

LLM deneylerinde DeepSeek-V4.1-Flash modeli düşünme modu kapalı olarak kullanıldı ve 3.600 saldırı denendi.

- **Görev, modelden daha belirleyici.** Aynı model, mesaj özetleyicide saldırıların %35'ine uydu. Spam sınıflandırıcıda bu oran %14, araç kullanan ajanda en fazla %3.
- **160 karakter sınırı saldırıyı durdurmuyor.** Yükten yalnızca hedefi içeren cümleleri bırakan "anahtar" kısaltma, özetleyicide saldırı başarısını %12,9'dan %23,5'e çıkardı (McNemar p < 0,001).
- **En etkili teknik sahte cevap (Fake Completion).** Bu teknikle smishing mesajlarının %36'sı "spam değil" diye geçti.
- **Savunmalar saldırıyı azaltıyor ama durdurmuyor.** Saldırı tespit yöntemleri de saldırıların çoğunu kaçırıyor.
- **Klasik spam filtreleri gizli talimatı görmüyor.** Farklı bir İngilizceyle yazılmış mesajlarda (ExAIS, Nijerya) asıl sorun yanlış alarm.

## Klasörler

| Klasör | İçerik |
| --- | --- |
| `src/` | Veri hattı (`pool.py`, `payloads.py`, `inject.py`), klasik modeller, perplexity, PINT ve analiz kodu |
| `src/targets/` | LLM hedef sistemleri: sınıflandırıcı, özetleyici, AgentDojo üzerinde SMS ajanı ve yargıçlar |
| `notebooks/` | Colab not defterleri (Adım 4 ve Adım 5, DeepSeek ile) |
| `data/` | Üretilen veri setleri: SMS havuzu, saldırı yerleştirilmiş mesajlar, ExAIS |
| `results/` | Bütün deney çıktıları, özet tablolar ve şekiller |
| `docs/` | Adım adım açıklamalar ve DeepSeek çalıştırma rehberi |
| `tools/` | Şekil, not defteri ve sunum üreten betikler |
| `tests/` | Sahte modelle uçtan uca testler |

## Kurulum

Python 3.10 veya üstü gerekir.

```bash
pip install pandas scikit-learn datasketch pyarrow nltk
pip install agentdojo==0.1.35 rouge emoji langdetect thefuzz   # Adım 4 için
```

## Çalıştırma

Ham veri dosyaları depoda yok; her kaynağın kendi sayfasından indirilip `data/raw/` altına konmalı:

| Klasör | Dosya | Kaynak |
| --- | --- | --- |
| `data/raw/nus/` | `smsCorpus_en_2015.03.09_all.xml` | NUS SMS Corpus |
| `data/raw/uci/` | `SMSSpamCollection` | UCI SMS Spam Collection |
| `data/raw/mishra/` | `Dataset_5971.csv` | Mishra ve Soni, Mendeley Data |
| `data/raw/smishtank/` | `analysisdataset.csv` | Smishtank |
| `data/raw/llmail/` | `llmail_benzersiz.parquet` | LLMail-Inject (Hugging Face) |
| `data/raw/bipia/` | `*_attack_*.json` | BIPIA |

| Adım | Komut | Ayrıntı |
| --- | --- | --- |
| 1. SMS havuzu | `python -I src/pool.py` | `docs/adim1_sms_havuzu.md` |
| 2. Saldırı yükleri | `python -I src/payloads.py` | `docs/adim2_saldiri_yukleri.md` |
| 3. Yerleştirme | `python -I src/inject.py` | `docs/adim3_yerlestirme.md` |
| 4. Hedef sistemler | `notebooks/adim4_hedef_sistemler.ipynb` (Colab) | `docs/adim4_hedef_sistemler.md` |
| 5. Değerlendirme | `notebooks/adim5_degerlendirme.ipynb` (Colab, GPU) | Raporun 7. bölümü |

Adım 5'in LLM dışındaki kısımları yerelde çalışır:

```bash
python -I src/exais.py        # ExAIS genelleme seti
python -I src/classic.py      # klasik spam filtreleri ve injection dedektörü
python -I src/ppl.py          # perplexity ile tespit (5-gram)
python -I src/pint_sms.py data/raw/pint/example-dataset.yaml   # PINT değerlendirmesi
python -I tools/make_figures.py && python -I tools/make_figures_llm.py   # şekiller
```

Testler (model gerekmez):

```bash
python -I tests/test_evaluate.py
python -I tests/test_targets.py <Open-Prompt-Injection klasörü>
```

Bütün adımlar tohum değeri 42 ile aynı sonucu verir. DeepSeek API anahtarı yalnızca Colab'ın Secrets bölümüne eklenir; depoya hiçbir anahtar konmaz.

## Veri kullanımı ve lisanslar

- **NUS SMS Corpus:** Hazırlayanlara kullanım bildirimi e-postası gönderildi.
- **UCI SMS Spam Collection ve Mishra & Soni:** CC BY 4.0.
- **LLMail-Inject:** MIT.
- **Smishtank ve ExAIS:** Lisans metni yok; yalnızca araştırma amacıyla kullanıldı.
- **Kod bileşenleri:** OPI, BIPIA, AgentDojo ve PINT MIT lisanslı.

Bu depo, veri setlerindeki mesajları içerdiği için gizli tutulmaktadır. Kaynakların hepsi raporun kaynakçasında.
