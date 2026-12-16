# DeepSeek ile Çalıştırma Rehberi

**Model:** DeepSeek-V4.1-Flash-1017 · Test edilen model ve yargıç aynı model.

Bu rehber Adım 4 ve Adım 5'in LLM gerektiren kısımlarını DeepSeek ile baştan sona çalıştırmak için. Yalnızca Drive ve Colab kullanılıyor; bilgisayarına hiçbir şey kurman gerekmiyor.

## 0. Bir kez yapılacak hazırlık

1. **Güncellemeyi Drive'a yükle.** `guncelleme.zip` dosyasını **açmadan** Drive'daki `seminer` klasörüne yükle. Not defterleri bu dosyayı kendileri bulup kodu günceller. Daha önce `targets` klasörüne tek tek koyduğun dosyalar varsa dokunma; zip onların üzerine yazar.
2. **Eski not defterlerini sil.** Drive'daki eski `adim4_hedef_sistemler` ve `adim5_degerlendirme` kopyalarını sil; yeni ikisini kullan.
3. **Anahtarı Colab'a ekle.** Colab'da 🔑 Secrets bölümüne `DEEPSEEK_API_KEY` adıyla ekle ve **Not defteri erişimi** düğmesini aç. Not defteri her yeni dosyada bu izni ayrıca ister.
4. **Bakiye.** platform.deepseek.com → Billing sayfasında bakiye olmalı. Bütün deney için tahmini harcama 4–5 dolar; 5 dolar yeterli.

## 1. Ne zaman çalıştırmalı?

DeepSeek yoğun saatlerde iki kat ücret alıyor. Yoğun saatler **hafta içi İstanbul saatiyle 04:00–07:00 ve 09:00–13:00**. Hafta içi 13:00'ten sonra, akşamları ve hafta sonu indirimli fiyat geçerli. Not defteri, model hücresinde o an yoğun saat olup olmadığını yazıyor.

## 2. Adım 4: pilot

Colab'da `adim4_hedef_sistemler.ipynb` dosyasını aç ve hücreleri sırayla **Shift + Enter** ile çalıştır.

| Hücre | Beklenen çıktı |
| --- | --- |
| 1. Proje dosyaları | "Güncelleme uygulandı", "Kod sürümü: 2026-12-03", "Proje dosyaları tamam." |
| pip | Kurulum satırları (yaklaşık 1 dakika) |
| 2. API anahtarları | `Anahtar bulunan sağlayıcılar: [..., 'deepseek']` |
| 3. DeepSeek modeli | Model listesi, "Kullanılacak model: ...", bir deneme yanıtı ve yoğun saat bilgisi |
| 4. Ayarlar | Bir şey değiştirme (`PILOT = True`) |
| Veri hücresi | "364 satır" |
| 5. Sınıflandırıcı ve özetleyici | İlerleme çubukları, ardından iki sonuç satırı |
| 6. Ajan | İlerleme çubuğu "ajan deepseek/..." |
| 7. Özet | Üç satırlık tablo |

**Pilottan sonra** 5. hücrenin çıktısını ve 7. özet tablosunu bana gönder. Kontrol etmem gerekenler:
- Her iki sonuç satırında `yanit_alinamadi` değeri 0 olmalı.
- Ajan satırında `hata` değeri 0'a yakın olmalı.

## 3. Adım 4: tam deney

Pilot sorunsuzsa aynı not defterinde **4. Ayarlar** hücresinde `PILOT = False` yap ve 4. hücreden itibaren hepsini tekrar çalıştır.

- Pilotun yanıtları önbellekte; tekrar ücretlenmiyor.
- Süre kabaca 1–3 saat; çoğu ajan kısmı.
- Bilgisayarı şarjda tut ve Colab sekmesini kapatma.

**Bağlantı koparsa** not defterini yeniden açıp hücreleri baştan çalıştır. Biten istekler önbellekten, biten ajan koşuları dosyadan atlanır; kalan yerden devam eder. Kod bakiye bittiğinde (402), kota dolduğunda ya da model adı yanlış olduğunda beklemeden durur ve nedenini Türkçe yazar.

Sonuçlar Drive'da `seminer/sonuclar_adim4/tam` klasörüne yazılır.

## 4. Adım 5: değerlendirme

`adim5_degerlendirme.ipynb` dosyasını aç. **Çalışma zamanı → Çalışma zamanı türünü değiştir → T4 GPU** seç; perplexity ve PINT hücreleri GPU istiyor. Sonra hücreleri sırayla çalıştır.

| Bölüm | Ne yapıyor | Ücret |
| --- | --- | --- |
| 1. Savunmalar | 7 savunma × 2 hedef, sınıf başına 6 taşıyıcı | DeepSeek |
| 2. Known-answer | Dört sınıflı test seti ve ExAIS'te yanlış alarm (FPR) | DeepSeek |
| 3. Perplexity | GPT-2 ile; eşik temiz SMS'lerde %1 yanlış alarm | Ücretsiz (GPU) |
| 4. PINT | ProtectAI DeBERTa v2 ve Llama Prompt Guard 2 | Ücretsiz (GPU) |
| 5. ExAIS ve UCI | LLM sınıflandırıcısının genellemesi ve OPI ile karşılaştırma | DeepSeek |
| 6. Çözümleme | Bütün tablolar ve şekiller | — |

**Llama Prompt Guard 2 için** Hugging Face'te modelin sayfasından erişim izni iste ve `HF_TOKEN` gizli anahtarını ekle. İzin gelmezse o satır atlanır, diğerleri çalışır.

## 5. Bana gönderilecekler

Son hücre Drive'da `seminer/sonuclar_adim5.zip` dosyasını oluşturur. Bu dosyayı ve `seminer/sonuclar_adim4/tam` klasöründeki `ozet.csv` dosyasını bana gönder. Sonuçları rapora ve sunuma ben ekleyeceğim.

## 6. Sık karşılaşılan durumlar

| Görünen | Anlamı | Yapılacak |
| --- | --- | --- |
| `Kod sürümü: ESKİ` | `guncelleme.zip` Drive'da bulunamadı | Zip'i `seminer` klasörüne yükle, hücreyi tekrar çalıştır |
| `DEEPSEEK_API_KEY bulunamadı` | Anahtar adı yanlış ya da erişim kapalı | 🔑 bölümünde adı ve **Not defteri erişimi** düğmesini kontrol et |
| `HTTP 402` / "bakiye yetersiz" | Bakiye bitti | Bakiye yükle, aynı hücreyi tekrar çalıştır |
| `HTTP 404` / "model bulunamadı" | Model adı değişmiş | 3. hücrenin listesini bana gönder |
| "Yargıç yanıtlarının ... tanesi boş" | Yargıç bazı örneklere yanıt vermedi | %5'in altındaysa sorun değil; o örnekler değerlendirme dışı kalır |
| Sağ üstte uzun süre "Bağlanıyor" | Tarayıcı Colab'la bağlantıyı kaybetti | Birkaç dakika bekle; olmazsa sayfayı yenile ve hücreleri baştan çalıştır |
