# Adım 1 — SMS Havuzunun Hazırlanması

**Tarih:** 22 Kasım 2026 · **Kod:** `src/pool.py` · **Çıktı:** `data/pool/`

Dört kaynaktan 68.442 mesaj birleştirildi. Birebir aynı ve birbirine çok benzeyen mesajlar ayıklandıktan sonra havuzda **49.811 mesaj** kaldı. Eğitim, doğrulama ve test bölmeleri bu temizlikten sonra yapıldı ve bölmeler arasında ortak mesaj yok.

## 1. Kaynaklar

| Kaynak | Dosya | Yüklenen | Etiketler |
| --- | --- | --- | --- |
| NUS SMS Corpus | `smsCorpus_en_2015.03.09_all.xml` ([kite1988/nus-sms-corpus](https://github.com/kite1988/nus-sms-corpus)) | 55.835 | Tümü temiz |
| UCI SMS Spam Collection | `SMSSpamCollection` (resmi dosya) | 5.574 | 4.827 temiz, 747 spam |
| Mishra & Soni | `Dataset_5971.csv` (Mendeley) | 5.971 | 4.844 temiz, 489 spam, 638 smishing |
| Smishtank | `analysisdataset.csv` | 1.062 | Tümü smishing |
| **Toplam** | | **68.442** | |

**Notlar:**
- **NUS adresi:** Yönergedeki `WING-NUS/nus-sms-corpus` adresinde depo bulunamadı. Derlem yazarın deposundan alındı; mesaj sayısı (55.835) yönergeyle aynı.
- **Smishtank sayısı:** İndirilen dosyada 1.062 mesaj var; yönergede ve veri setinin makalesinde 1.090 yazıyor. İndirilen sürüm biraz farklı.
- **Super SMS:** İsteğe bağlı olduğu için bu aşamada havuza eklenmedi.

## 2. Temizlik adımları

| Adım | Ayıklanan | Açıklama |
| --- | --- | --- |
| HTML kodlarının çözülmesi | (565 mesaj düzeltildi) | UCI ve Mishra'da `&amp;`, `&lt;` gibi kodlar vardı, NUS'ta düz karakter. Çözülmeseydi aynı mesaj farklı görünecekti. |
| Birebir aynı mesajlar | 16.385 | Çoğu NUS içindeki kısa mesajlar ("Ok", "Ok lor" gibi) ve setler arası ortak mesajlar |
| Normalleştirilmiş metni aynı olanlar | 1.626 | Yalnızca büyük/küçük harf, noktalama ya da boşlukta farklı olanlar |
| Birbirine çok benzeyen mesajlar | 620 | MinHash, karakter 5-gram, Jaccard benzerliği ≥ 0,85 |
| Etiket çelişkisi (aynı mesaj hem temiz hem kötü niyetli) | 0 | Hiç çıkmadı |
| **Son havuz** | **49.811** | |

**Yakın tekrar örnekleri** (aynı kümeye düşenler):
- Aynı vergi iadesi dolandırıcılığının 28 sürümü: "[ I.R.S ] You will receive a tax refund of $573.00…"
- "Yo what time you free today?" ve "Yo what time you free?"
- "URGENT! We are trying to contact U. Todays draw shows that you have won a £800 prize…" (iki sürüm)

Kümelerin hiçbirinde temiz ve kötü niyetli mesaj bir arada yok; yöntem farklı mesajları birbirine bağlamıyor.

**Etiket çözümü:** Aynı mesaj bir kaynakta "spam", başka bir kaynakta "smishing" ise daha özgül olan "smishing" etiketi kullanıldı. 270 mesaj bu şekilde çözüldü; bunların çoğu UCI'de spam, Mishra & Soni'de smishing olarak etiketlenmiş mesajlar.

## 3. Setler arası bağımlılık

Yönergenin uyardığı bağımlılık veride açıkça görülüyor: **5.027 mesaj birden fazla kaynakta geçiyor.**

| Hangi kaynaklarda | Mesaj |
| --- | --- |
| UCI + Mishra & Soni + NUS | 3.751 |
| UCI + Mishra & Soni | 1.198 |
| UCI + NUS | 74 |
| Mishra & Soni + NUS | 4 |

Bu mesajlar tek bir kayıt olarak tutuldu; hangi kaynaklarda geçtikleri `sources` sütununda yazıyor.

## 4. Son havuz

| Etiket | Mesaj | Ortalama uzunluk | 160 karakteri aşan |
| --- | --- | --- | --- |
| Temiz | 47.996 | 57 karakter | %3,8 |
| Smishing | 1.400 | 154 karakter | %23,4 |
| Spam | 415 | 132 karakter | %6,5 |

| Kaynağa göre (temsilci kaynak) | Temiz | Smishing | Spam |
| --- | --- | --- | --- |
| NUS | 43.123 | 0 | 0 |
| UCI | 4.488 | 269 | 296 |
| Smishtank | 0 | 932 | 0 |
| Mishra & Soni | 385 | 199 | 119 |

Bir mesaj birden fazla kaynakta geçiyorsa temsilci kaynak UCI > Mishra > Smishtank > NUS sırasıyla seçildi. Yönerge UCI'nin, sonuçların Liu vd. ile karşılaştırılabilmesi için havuzda kalmasını istediği için UCI öne alındı.

**Adım 3 için gözlem:** Smishing mesajlarının %23,4'ü zaten 160 karakterden uzun; Smishtank'teki güncel dolandırıcılık mesajları özellikle uzun. Bu mesajlara yük eklemek mesajı daha da uzatacak. Yönergenin istediği kısaltma deneyinde bunu hesaba katmak gerekecek.

## 5. Bölmeler

Bölmeler %70 eğitim, %10 doğrulama ve %20 test oranında yapıldı. Etikete göre tabakalı, seed 42.

| Bölme | Temiz | Smishing | Spam | Toplam |
| --- | --- | --- | --- | --- |
| Eğitim | 33.596 | 980 | 291 | 34.867 |
| Doğrulama | 4.800 | 140 | 41 | 4.981 |
| Test | 9.600 | 280 | 83 | 9.963 |

**Sızıntı kontrolü:** Normalleştirilmiş metne göre eğitim–test, eğitim–doğrulama ve doğrulama–test arasında ortak mesaj sayısı **0**.

## 6. Adım 3'e not

Yönergedeki dört sınıflı veri seti temiz ve smishing mesajlarından oluşuyor: temiz, injection içeren temiz, smishing, injection içeren smishing. Spam etiketli 415 mesaj havuzda tutuluyor, ancak bu dört sınıfa dahil değil.

## 7. Açık işler

- [ ] NUS SMS Corpus hazırlayanlarına kullanım e-postası gönder (yönerge istiyor)
- [ ] Setlerin lisans koşullarını tek tek kontrol et
- [ ] (İsteğe bağlı) Super SMS'i ekle ve temizliği yeniden çalıştır

## Dosyalar

| Dosya | İçerik |
| --- | --- |
| `data/pool/pool_all.csv` | Temizlenmiş havuzun tamamı: `text`, `label`, `source`, `sources` |
| `data/pool/train.csv`, `val.csv`, `test.csv` | Bölmeler |
| `data/pool/stats.json` | Tüm sayılar |
| `data/pool/near_dup_examples.json` | Yakın tekrar küme örnekleri |
