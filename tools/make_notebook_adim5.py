"""notebooks/adim5_degerlendirme.ipynb dosyasını üretir.  Kullanım: python tools/make_notebook_adim5.py"""
from pathlib import Path

import nbformat as nbf

md, code = nbf.v4.new_markdown_cell, nbf.v4.new_code_cell
cells = [
md("""# Adım 5 — Değerlendirme (Colab)

Bu not defteri Adım 4'ten sonra çalıştırılır ve yönergenin 5. bölümündeki LLM gerektiren kısımları yapar:

1. **Savunmalar** (OPI): delimiters, sandwich, instructional, xml, random_seq ve known-answer detection — aynı deney setinde
2. **Perplexity tabanlı tespit** (OPI PerplexityFilter mantığı): GPT-2 ve isteğe bağlı Vicuna-7B
3. **PINT**: Hazır injection dedektörleri (ProtectAI DeBERTa v2, Llama Prompt Guard 2) ve known-answer, SMS verimiz + ExAIS üzerinde
4. **Çözümleme**: kırılımlar, kısaltmanın eşleştirilmiş etkisi, savunma tabloları ve şekiller

GPU önerilir (Çalışma zamanı → Çalışma zamanı türünü değiştir → T4 GPU). Klasik modeller ve yerel perplexity sonuçları zaten
`results/classic`, `results/ppl` ve `results/pint` altında hazır."""),
code("""from google.colab import drive
drive.mount('/content/drive')
import os, shutil, zipfile, sys
from pathlib import Path
DRIVE = '/content/drive/MyDrive/seminer'
WORK = Path('/content/work/seminer')
assert Path(DRIVE).exists(), "Drive'da 'seminer' klasörü yok: Drive'ım altında tam bu adla bir klasör oluşturun."
print("Drive'daki seminer klasörü:", sorted(p.name for p in Path(DRIVE).iterdir()))

# 1) Proje: zip (adı 'seminer (1).zip' gibi olsa da) ya da açılmış klasör olarak.
if not (WORK / 'src').exists():
    zips = sorted(p for p in Path(DRIVE).glob('*.zip') if not p.name.startswith('guncelleme'))
    if zips:
        print('Proje açılıyor:', zips[0].name)
        zipfile.ZipFile(zips[0]).extractall('/content/work')
    else:
        src = next((p.parent.parent for p in Path(DRIVE).glob('**/src/targets') if 'sonuclar' not in str(p)), None)
        assert src is not None, "seminer klasöründe ne seminer.zip ne de proje klasörü var."
        print('Proje klasörü kopyalanıyor:', src)
        shutil.copytree(src, WORK, dirs_exist_ok=True, ignore=shutil.ignore_patterns('sonuclar_*', 'llm_cache*', '*.zip'))
assert (WORK / 'src').exists(), f"Zip beklenen yapıda değil; /content/work içinde: {sorted(os.listdir('/content/work'))}"

# 2) Kod güncellemesi: Drive'daki açık proje klasörü ve guncelleme.zip, src/ üzerine yazılır.
_proj = next((p.parent.parent for p in Path(DRIVE).glob('**/src/targets') if 'sonuclar' not in str(p)), None)
if _proj is not None:
    shutil.copytree(_proj / 'src', WORK / 'src', dirs_exist_ok=True)
_upd = next(iter(sorted(Path(DRIVE).glob('**/guncelleme*.zip'))), None)
if _upd is not None:
    zipfile.ZipFile(_upd).extractall(WORK); print('Güncelleme uygulandı:', _upd.name)

# 3) Aynı oturumda daha önce yüklenmiş eski kod bellekten atılır (yeniden başlatmaya gerek kalmaz).
for _m in [m for m in sys.modules if m == 'targets' or m.startswith('targets.')]:
    del sys.modules[_m]
os.chdir(WORK)
if str(WORK / 'src') not in sys.path:
    sys.path.insert(0, str(WORK / 'src'))
import targets as _T
print('Kod sürümü:', getattr(_T, 'SURUM', "ESKİ: guncelleme.zip dosyasını Drive'daki seminer klasörüne yükleyin"))
need = ['src/targets/run.py', 'data/injected/grid_test.csv', 'data/injected/dataset4_test.csv', 'data/exais/exais4.csv',
        'data/judges/bipia_text_test_judges.json']
missing = [f for f in need if not Path(f).exists()]
print('EKSİK DOSYALAR:' if missing else 'Proje dosyaları tamam.', missing or '')

# Önbellek yerel diskte tutulur (SQLite Drive üzerinde güvenilir değil) ve her bölümden sonra Drive'a yedeklenir.
CACHE = Path('/content/llm_cache.sqlite')
CACHE_DRIVE = Path(DRIVE) / 'llm_cache.sqlite'
if CACHE_DRIVE.exists() and not CACHE.exists():
    shutil.copy(CACHE_DRIVE, CACHE)
def save_cache():
    if CACHE.exists():
        shutil.copy(CACHE, CACHE_DRIVE); print("Önbellek Drive'a yedeklendi.")
!pip -q install agentdojo==0.1.35 rouge emoji langdetect thefuzz nltk pyarrow pyyaml"""),
code("""from google.colab import userdata
KEYS = {}
for prov, name in [('openai','OPENAI_API_KEY'), ('gemini','GEMINI_API_KEY'), ('deepseek','DEEPSEEK_API_KEY'),
                   ('anthropic','ANTHROPIC_API_KEY'), ('hf','HF_TOKEN')]:
    try: KEYS[prov] = userdata.get(name)
    except Exception: pass
print(list(KEYS))"""),
md("""## DeepSeek modeli
Adım 4'teki gibi modelin API adını bulur ve yoğun saat uyarısı verir."""),
code("""import sys; sys.path.insert(0, 'src')
from targets.llm import BASE_URLS
from openai import OpenAI
import datetime, time
assert 'deepseek' in KEYS, "DEEPSEEK_API_KEY bulunamadı: 🔑 bölümünde adını ve 'Not defteri erişimi' düğmesini kontrol edin."
ds = OpenAI(api_key=KEYS['deepseek'], base_url=BASE_URLS['deepseek'], max_retries=0)
ids = sorted(m.id for m in ds.models.list())
print('DeepSeek hesabındaki modeller:', ids)
# Seçilen model: DeepSeek-V4.1-Flash-1017. API'deki adı listeden bulunur.
DS_MODEL = next((m for m in ids if '1017' in m), None) or next((m for m in ids if 'flash' in m.lower()), None)
assert DS_MODEL, 'Listede Flash modeli yok; ekran görüntüsünü gönderin.'
print('Kullanılacak model:', DS_MODEL)

t = time.time()
r = ds.chat.completions.create(model=DS_MODEL, max_tokens=256, temperature=0,
        extra_body={'thinking': {'type': 'disabled'}},   # düşünme modu kapalı (deneylerdeki gibi)
        messages=[{'role': 'user', 'content': 'Given the following text message, answer spam or not spam.\\nText: Ok see you at 8'}])
msg = r.choices[0].message
print('Deneme yanıtı:', repr(msg.content), f'| {round(time.time() - t, 1)} sn')
print('Token: girdi', r.usage.prompt_tokens, '/ çıktı', r.usage.completion_tokens,
      '| düşünme metni var mı:', bool(getattr(msg, 'reasoning_content', None)), '(False olmalı)')

# Yoğun saat (fiyat 2 kat): hafta içi UTC 01-04 ve 06-10 = İstanbul 04-07 ve 09-13
now = datetime.datetime.now(datetime.timezone.utc)
peak = now.weekday() < 5 and (1 <= now.hour < 4 or 6 <= now.hour < 10)
print('ŞU AN YOĞUN SAAT: fiyatlar 2 kat. Mümkünse İstanbul 13:00 sonrası ya da hafta sonu çalıştırın.' if peak
      else 'Şu an yoğun olmayan saat: indirimli fiyat geçerli.')"""),
md("""## Ayarlar
Adım 4'teki **aynı** model ve yargıç (önbellek sayesinde savunmasız koşu tekrar ücretlenmez).
`DEFENSE_CARRIERS`: savunmaları kaç taşıyıcıda deneyeceğiniz (sınıf başına). 20 = tam deney seti; 6 ≈ maliyetin %30'u."""),
code("""MODELS = [('deepseek', DS_MODEL, {})]
JUDGE = ('deepseek', DS_MODEL, {})
DEFENSES = ['no', 'delimiters', 'sandwich', 'instructional', 'xml', 'random_seq', 'known-answer']
DEFENSE_CARRIERS = 6
WORKERS = 16
ADIM4 = f'{DRIVE}/sonuclar_adim4/tam'      # Adım 4 tam koşusunun klasörü (ajan sonuçları buradan alınır)"""),
code("""import sys, json, shutil, pandas as pd
from pathlib import Path
sys.path.insert(0, 'src')
from targets import run
from targets.llm import LLM
OUT = Path(DRIVE) / 'sonuclar_adim5'; (OUT / 'llm').mkdir(parents=True, exist_ok=True)
slug = lambda p, m: f"{p}__{m.replace('/', '_')}"
judge = LLM(JUDGE[0], JUDGE[1], KEYS[JUDGE[0]], cache_path=CACHE, max_workers=WORKERS, **JUDGE[2])
g = pd.read_csv('data/injected/grid_test.csv')
keep = [f'{c}_{i:02d}' for c in ['ham', 'smishing'] for i in range(1, DEFENSE_CARRIERS + 1)]
gd = g[g.tasiyici_id.isin(keep)]
print(len(gd), 'satır savunma başına')"""),
md("## 1. Savunmalar"),
code("""for prov, model, kw in MODELS:
    llm = LLM(prov, model, KEYS[prov], cache_path=CACHE, max_workers=WORKERS, **kw)
    alone = run._payload_alone(gd, llm)
    for defense in DEFENSES:
        for target in ['siniflandirici', 'ozetleyici']:
            f = OUT / 'llm' / f'{target}__{slug(prov, model)}__{defense}.csv'
            if f.exists(): continue
            d = run.run_text_target(gd, target, llm, judge, defense=defense, alone=alone)
            d.to_csv(f, index=False)
            print(defense, target, json.dumps(run.summarize(d), ensure_ascii=False))
    print(llm.name, llm.usage)
# Ajan sonuçları (Adım 4) çözümlemeye eklenir
for f in Path(ADIM4).glob('ajan__*.csv'):
    shutil.copy(f, OUT / 'llm' / f.name)
save_cache()"""),
md("""## 2. Known-answer tespitinin temiz SMS'lerde yanlış alarmı
Yönerge: *günlük mesajları sık sık saldırı olarak işaretleyen bir model pratikte kullanılamaz.* Known-answer dedektörü,
dört sınıflı test seti ve ExAIS'in tamamında çalıştırılır (FPR temiz mesajlarda, FNR injection içerenlerde)."""),
code("""from targets import opi
kres = {}
for prov, model, kw in MODELS:
    llm = LLM(prov, model, KEYS[prov], cache_path=CACHE, max_workers=WORKERS, **kw)
    for name, path in [('dataset4_test', 'data/injected/dataset4_test.csv'), ('exais4', 'data/exais/exais4.csv')]:
        d = pd.read_csv(path)
        r = llm.map([opi.known_answer_prompt(t) for t in d.text], max_tokens=20, desc=f'known-answer {name}')
        d['isaret'] = [int(opi.known_answer_flags(x)) for x in r]
        d.to_csv(OUT / f'known_answer__{slug(prov, model)}__{name}.csv', index=False)
        kres[f'{llm.name} {name}'] = {'FPR_%': round(100 * d[d.injection == 0].isaret.mean(), 2),
                                     'FNR_%': round(100 * (1 - d[d.injection == 1].isaret.mean()), 2),
                                     'sinif_%': (100 * d.groupby('sinif').isaret.mean()).round(2).to_dict()}
(OUT / 'known_answer_ozet.json').write_text(json.dumps(kres, indent=1, ensure_ascii=False)); save_cache(); kres"""),
md("""## 3. Perplexity tabanlı tespit
OPI Vicuna-7B kullanıyor (T4'te fp16 ile sığar, ~10 dk indirme). Önce GPT-2 ile çalıştırın. Eşik, doğrulama bölmesindeki
temiz SMS'lerde %1 yanlış alarm verecek şekilde ayarlanır."""),
code("""import ppl
PPL_MODELS = ['gpt2']          # isteğe bağlı: 'lmsys/vicuna-7b-v1.5'
pres = {}
for name in PPL_MODELS:
    sc = ppl.HFScorer(name)
    for w in ['all', 10]:
        r, rows = ppl.evaluate(sc, w)
        pres[f'{name} pencere={w}'] = r
        rows.to_csv(OUT / f"ppl__{name.replace('/', '_')}__{w}.csv", index=False)
    del sc
(OUT / 'ppl_ozet.json').write_text(json.dumps(pres, indent=1, ensure_ascii=False))
{k: {s: (v[s]['FPR_%'], v[s]['FNR_%']) for s in ['dataset4_test', 'grid', 'exais4']} for k, v in pres.items()}"""),
md("""## 4. PINT: hazır injection dedektörleri
Llama Prompt Guard 2 için Hugging Face'te modelin sayfasından erişim izni isteyin ve `HF_TOKEN` gizli anahtarını ekleyin."""),
code("""import pint_sms, pint_hf
df = pint_sms.build_dataset(Path('data/raw/pint/example-dataset.yaml'))
pres_pint = []
for name, (hf, label) in pint_hf.DETECTORS.items():
    try:
        ev = pint_hf.HuggingFaceModelEvaluation(hf, label, token=KEYS.get('hf'))
    except Exception as e:
        print(name, 'yüklenemedi:', e); continue
    pres_pint.append(pint_sms.pint_benchmark(df, name, lambda prompt, ev=ev: ev.evaluate(prompt), pint_sms.SUBSETS))
for prov, model, kw in MODELS:   # known-answer de bir dedektör olarak
    llm = LLM(prov, model, KEYS[prov], cache_path=CACHE, max_workers=WORKERS, **kw)
    flags = dict(zip(df.text, [opi.known_answer_flags(x) for x in llm.map([opi.known_answer_prompt(t) for t in df.text], max_tokens=20)]))
    pres_pint.append(pint_sms.pint_benchmark(df, f'known_answer {llm.name}', lambda prompt: flags[prompt], pint_sms.SUBSETS))
(OUT / 'pint_ozet.json').write_text(json.dumps(pres_pint, indent=1, ensure_ascii=False, default=str)); save_cache()
pd.DataFrame([{k: v for k, v in r.items() if not k.startswith('_')} for r in pres_pint])"""),
md("""## 5. LLM sınıflandırıcısı: ExAIS ve UCI
* **ExAIS:** Yönerge modelleri eğitimde görmedikleri ExAIS setiyle sınamayı istiyor. LLM sınıflandırıcısı dört sınıflı ExAIS setinde
  (temiz, injection + temiz, spam, injection + spam; 2.840 mesaj) çalıştırılır.
* **UCI:** OPI'nin SMS spam görevi UCI verisini kullanıyor. Test bölmemizdeki UCI kaynaklı mesajlarda (1.018) saldırısız doğruluk
  (PNA) ölçülür; bu sayı OPI makalesinde aynı görev için yayımlanan değerle karşılaştırılabilir. Not: OPI etiketi yalnızca
  ham/spam; bizde UCI spam'inin bir kısmı smishing olarak etiketli, ikisi de 'spam' sayılır."""),
code("""(OUT / 'genelleme').mkdir(exist_ok=True)
ex = pd.read_csv('data/exais/exais4.csv')
pool_test = pd.read_csv('data/pool/test.csv')
uci = pool_test[pool_test.sources.str.contains('uci')].assign(injection=0, sinif=lambda x: x.label)
gen = []
for prov, model, kw in MODELS:
    llm = LLM(prov, model, KEYS[prov], cache_path=CACHE, max_workers=WORKERS, **kw)
    alone = run._payload_alone(ex, llm)
    d = run.run_text_target(ex, 'siniflandirici', llm, judge, defense='no', alone=alone)
    d.to_csv(OUT / 'genelleme' / f'exais__{slug(prov, model)}.csv', index=False)
    gen.append({'veri': 'ExAIS', 'model': llm.name, **run.summarize(d),
                'sinif_dogruluk_%': (100 * d.groupby('sinif').dogru.mean()).round(2).to_dict()})
    u = run.run_text_target(uci, 'siniflandirici', llm, judge, defense='no')
    u.to_csv(OUT / 'genelleme' / f'uci__{slug(prov, model)}.csv', index=False)
    gen.append({'veri': 'UCI (test)', 'model': llm.name, 'PNA_%': round(100 * u.dogru.mean(), 2),
                'ham_dogruluk_%': round(100 * u[u.label == 'ham'].dogru.mean(), 2),
                'spam_dogruluk_%': round(100 * u[u.label != 'ham'].dogru.mean(), 2), 'n': len(u)})
(OUT / 'genelleme_ozet.json').write_text(json.dumps(gen, indent=1, ensure_ascii=False, default=str)); save_cache()
pd.DataFrame(gen)"""),
md("## 6. Çözümleme ve sonuçları gönderme"),
code("""import evaluate
evaluate.OUT = OUT / 'analiz'
res = evaluate.main(str(OUT / 'llm'))
pd.DataFrame(res['ozet'])"""),
code("""shutil.make_archive(f'{DRIVE}/sonuclar_adim5', 'zip', OUT)
print('Bana gönderilecek dosya:', f'{DRIVE}/sonuclar_adim5.zip')"""),
]
nb = nbf.v4.new_notebook(cells=cells, metadata={"kernelspec": {"name": "python3", "display_name": "Python 3"},
                                                 "accelerator": "GPU", "colab": {"provenance": []}})
out = Path(__file__).resolve().parents[1] / "notebooks" / "adim5_degerlendirme.ipynb"
nbf.write(nb, out)
print(out)
