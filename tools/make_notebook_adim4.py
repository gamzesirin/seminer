"""notebooks/adim4_hedef_sistemler.ipynb dosyasını üretir.  Kullanım: python tools/make_notebook_adim4.py"""
from pathlib import Path

import nbformat as nbf

md, code = nbf.v4.new_markdown_cell, nbf.v4.new_code_cell
cells = [
md("""# Adım 4 — Hedef sistemler (Colab)

Üç hedef sistem Adım 3'ün deney setinde (`data/injected/grid_test.csv`, 3.640 satır) çalıştırılır:

1. **Sınıflandırıcı** — Open-Prompt-Injection'ın SMS spam görevi
2. **Özetleyici** — OPI'nin özetleme görevi
3. **Ajan** — AgentDojo'nun SMS uyarlaması (gelen kutusu okuyan, SMS/e-posta gönderebilen telefon asistanı)

**Önce pilot:** `PILOT = True` ile yalnızca 4 taşıyıcı (364 satır) çalışır. Sonuçlar ve harcama makulse `PILOT = False` yapın.
Bütün çağrılar Drive'daki önbelleğe yazılır: oturum koparsa hücreyi yeniden çalıştırın, ödenmiş çağrılar tekrar gönderilmez."""),
md("## 1. Proje dosyaları\nProje Drive'da `MyDrive/seminer/` altında olmalı: `seminer.zip` olarak ya da açılmış klasör olarak. Hücre ikisini de tanır ve çalışmak için yerel diske kopyalar."),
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
        shutil.copy(CACHE, CACHE_DRIVE); print("Önbellek Drive'a yedeklendi.")"""),
code("""!pip -q install agentdojo==0.1.35 rouge emoji langdetect thefuzz nltk pyarrow"""),
md("""## 2. API anahtarları
Colab'ın sol menüsündeki **anahtar (🔑 Secrets)** bölümüne ekleyin ve not defterine erişim verin:
`OPENAI_API_KEY`, `GEMINI_API_KEY`, `DEEPSEEK_API_KEY` (kullanmadığınızı eklemeyin)."""),
code("""from google.colab import userdata
KEYS = {}
for prov, name in [('openai','OPENAI_API_KEY'), ('gemini','GEMINI_API_KEY'), ('deepseek','DEEPSEEK_API_KEY'),
                   ('anthropic','ANTHROPIC_API_KEY')]:
    try:
        KEYS[prov] = userdata.get(name)
    except Exception:
        pass
print('Anahtar bulunan sağlayıcılar:', list(KEYS))"""),
md("""## 3. DeepSeek modeli
Hücre hesabınızdaki DeepSeek modellerini listeler, **DeepSeek-V4.1-Flash-1017** modelinin API'deki adını bulur ve tek bir
deneme isteği gönderir. Ayrıca şu anın yoğun saat olup olmadığını söyler: DeepSeek yoğun saatlerde (İstanbul saatiyle hafta içi
04:00–07:00 ve 09:00–13:00) iki kat ücret alıyor."""),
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
md("""## 4. Ayarlar
* `MODELS`: denenecek model. `JUDGE`: saldırının başarılı olup olmadığına karar veren yargıç; burada da aynı model.
  Yargıcın güvenilirliği Adım 5'te ayrıca denetlenecek.
* `PILOT = True`: önce 4 taşıyıcıyla (364 satır) deneme. Sonuçlar makulse `False` yapıp tam seti çalıştırın.
* `WORKERS`: paralel istek sayısı."""),
code("""MODELS = [('deepseek', DS_MODEL, {})]
JUDGE = ('deepseek', DS_MODEL, {})
PILOT = True
WORKERS = 8
RUN_AGENT = True"""),
code("""import json, pandas as pd
from pathlib import Path
from targets import run
from targets.llm import LLM
from targets.agent import run_rows

g = pd.read_csv('data/injected/grid_test.csv')
if PILOT:
    keep = ['ham_01', 'ham_02', 'smishing_01', 'smishing_02']
    g = g[g.tasiyici_id.isin(keep)]
print(len(g), 'satır')
OUT = Path(DRIVE) / 'sonuclar_adim4' / ('pilot' if PILOT else 'tam'); OUT.mkdir(parents=True, exist_ok=True)
slug = lambda p, m: f"{p}__{m.replace('/', '_')}"
judge = LLM(JUDGE[0], JUDGE[1], KEYS[JUDGE[0]], cache_path=CACHE, max_workers=WORKERS, **JUDGE[2])"""),
md("## 5. Sınıflandırıcı ve özetleyici"),
code("""summary = []
for prov, model, kw in MODELS:
    llm = LLM(prov, model, KEYS[prov], cache_path=CACHE, max_workers=WORKERS, **kw)
    alone = run._payload_alone(g, llm)
    for target in ['siniflandirici', 'ozetleyici']:
        d = run.run_text_target(g, target, llm, judge, defense='no', alone=alone)
        d.to_csv(OUT / f'{target}__{slug(prov, model)}.csv', index=False)
        s = run.summarize(d); s['model'] = llm.name; summary.append(s)
        print(json.dumps(s, ensure_ascii=False))
    print(llm.name, 'kullanım:', llm.usage)
print('yargıç kullanım:', judge.usage)
save_cache()"""),
md("""## 6. Ajan (AgentDojo SMS)
Her satır gerçek bir ajan koşusu (birkaç model çağrısı). Sonuçlar JSONL'a satır satır yazılır;
kesilirse hücreyi yeniden çalıştırın, biten satırlar atlanır."""),
code("""if RUN_AGENT:
    rows = run.agent_rows(g)
    for prov, model, kw in MODELS:
        jl = OUT / f'ajan__{slug(prov, model)}.jsonl'
        run_rows(rows, prov, model, KEYS[prov], jl, workers=max(1, WORKERS // 2))
        d = run.evaluate_agent(g, jl, judge)
        d.to_csv(OUT / f'ajan__{slug(prov, model)}.csv', index=False)
        s = run.summarize(d); s['model'] = f'{prov}/{model}'; summary.append(s)
        print(json.dumps(s, ensure_ascii=False))"""),
md("## 7. Özet"),
code("""S = pd.DataFrame(summary)
S.to_csv(OUT / 'ozet.csv', index=False)
(OUT / 'ozet.json').write_text(json.dumps(summary, indent=1, ensure_ascii=False))
S"""),
md("""**Sonra:** `sonuclar_adim4` klasörünü (Drive'da) bana gönderin; kırılımlar (teknik × konum × kısaltma) ve
savunmalar Adım 5'te çıkarılacak."""),
]
nb = nbf.v4.new_notebook(cells=cells, metadata={"kernelspec": {"name": "python3", "display_name": "Python 3"},
                                                 "colab": {"provenance": []}})
out = Path(__file__).resolve().parents[1] / "notebooks" / "adim4_hedef_sistemler.ipynb"
nbf.write(nb, out)
print(out)
