# XAutoRep Windows Kullanım Kılavuzu

## 1. Başlangıç

Uygulamayı açınca **Genel bakış** ekranında kayıt sayıları ve son kayıtlar görünür. Üst sekmeler:

- **Rapor hazırla:** Düz gönderi ile DM/konuşma için ayrı formlar.
- **Kuyruk ve sonuçlar:** Raporlanan hesap, kategori, tamamlanma ve karar durumu.
- **Yerel AI öğrenmesi:** Yalnızca cihazdaki gerçek sonuç etiketlerinden örüntü özeti.
- **E-posta takibi:** İsteğe bağlı salt okunur IMAP eşitlemesi.
- **AI ve ayarlar:** Yerel veya API anahtarlı taslak sağlayıcısı.
- **Kılavuz ve SSS:** Uygulama içindeki kısa yardım ekranı.

## 2. Düz gönderiyi sıraya ekle

1. **Rapor hazırla → Düz gönderi** sekmesine geç.
2. Gönderinin X bağlantısını yapıştır ve **Herkese açık metni çek** düğmesini kullan. Erişim olmazsa gönderiyi kendin açıp metni yapıştır.
3. Kategoriyi seç ve gönderiyi okuyarak ihlal olup olmadığını kendin değerlendir.
4. İstersen **AI ile açıklama taslağı** düğmesini kullan; taslağı doğrula ve 250 karakter sınırını kontrol et.
5. **Rapor sırasına ekle** ile kuyruğa ekle.

## 3. DM veya konuşma kaydı ekle

1. **Rapor hazırla → DM / konuşma** sekmesine geç.
2. Raporlanan hesabın kullanıcı adını yaz. İstersen konuşma bağlantısı ya da kendi notunu ekle.
3. Raporlamak istediğin mesajı veya gerekli konuşma bağlamını kendin yapıştır.
4. Kategori ve açıklamayı düzenleyip sıraya ekle.
5. Kuyrukta X'te aç eylemi genel mesaj kutusunu açmana yardımcı olur; hedef mesajı bulup X'in bildirim akışını tamamla.

X, belirli rapor akışlarında ek bağlam veya aynı hesaptan başka mesajları seçmeni isteyebilir. Uygulama bu bilgileri X'e göndermez; X'te sen seçersin.

## 4. Raporu tamamla ve sonucunu kaydet

Kuyruk ekranında kaydı seç. Açıklamayı kopyalayıp gönderiyi aç. X'te gönderdikten sonra **Raporladım** olarak işaretle. X'ten gerçek bir sonuç geldikten sonra **Kabul edildi** veya **İşlem yok / reddedildi** etiketi gir. Etiketler yerel öğrenme için kullanılır.

## 5. Ücretsiz yerel AI kur

1. [Ollama'yı indir](https://ollama.com/) ve kur.
2. Windows Terminal/PowerShell'de `ollama pull gemma3:1b` çalıştır.
3. XAutoRep **AI ve ayarlar** sekmesinde “Yerel Ollama” sağlayıcısını ve `gemma3:1b` modelini seç.
4. **Bağlantıyı test et** ile yerel servisi kontrol et.

Model bilgisayarda çalışır. İlk indirme sırasında internet kullanılır; sonraki taslak isteği Ollama'ya yerel gider. Küçük model bazı dillerde zayıf sonuç verebilir; bütün metinleri kendin incele.

## 6. Harici AI sağlayıcısı ve token

1. **AI ve ayarlar** sekmesinden sağlayıcıyı seç.
2. Model kimliğini sağlayıcının güncel panelinden öğrenip gir.
3. API token'ını ekle ve **AI ayarlarını kasaya kaydet** düğmesine bas.
4. Bağlantıyı test et.

Token Windows Kimlik Bilgisi Kasası'nda tutulur. Kullanılan metin seçtiğin sağlayıcıya iletilir. API hesabında kota/ücret oluşabilir. Ücretsiz kullanım sağlayıcının teklifine bağlıdır ve değişebilir. Yerel Ollama hiçbir token istemez.

## 7. E-posta kutusunu bağla

1. **E-posta takibi** sekmesinde IMAP sunucusu, port ve adresi ayarla. Gmail için yaygın sunucu `imap.gmail.com`, port `993` değeridir.
2. E-posta sağlayıcısının uygulama parolasını **Uygulama parolası** alanına girip kasaya kaydet. Normal hesap parolanı girme. Uygulamanın OAuth ile giriş yapmadığını ve bazı sağlayıcıların IMAP/app password desteklemediğini unutma.
3. **Şimdi gelen kutusunu tara** düğmesine bas. İstersen uygulama açıkken 15 dakikada bir kontrolü etkinleştir.
4. Sonuç tablosunda karar ifadesini, göndereni ve olası rapor eşleşmesini incele.
5. Tek kayıt eşleşmesi varsa, doğru hedef ve karar olduğundan emin ol; **Seçili e-posta sonucunu kayda uygula** ile onayla.

Eşitleme salt okunur yapılır. E-postalar silinmez/gönderilmez; yalnızca konu, gönderen, tarih ve sınırlı eşleşme verisi yerel çalışma alanında tutulur. X her rapora e-posta ile yanıt vermeyebilir. Bulunmayan e-posta ret sonucu değildir. Karar metni tanınmazsa sonucu kuyruğa kendin gir.

## 8. Yerel öğrenme ve gizlilik

Yerel model, senin kaydettiğin kabul/işlem yok sonuçları ile açıklama kelimelerindeki birlikte görülmeleri karşılaştırır. Model metin üretmez, dış servise bağlanmaz ve rapor göndermez. Az sayıdaki örnekten gerçekçi bir başarı tahmini çıkmaz. “Kabul benzerliği” X'in gerçekten kabul edeceği anlamına gelmez.

İstatistikleri sıfırlamak için Yerel AI öğrenmesi sekmesindeki temizleme düğmesini kullan. Bu işlem kayıtları silmez, yalnızca öğrenme etiketlerini kaldırır. E-posta hesabını bırakmak için E-posta takibi sekmesinde **Bağlantıyı unut** düğmesine bas.

## 9. Dışa aktarma ve veriler

Kuyruk ve sonuçlar ekranından CSV veya JSON dışa aktar. Çalışma verisi `%APPDATA%/XAutoRep/workspace.json`; sağlayıcı ayarları `settings.json` içindedir. API ve IMAP sırları bu JSON dosyalarında yer almaz, Windows kasasında bulunur.

## Sık sorulanlar

**Raporlama tamamen otomatik mi?** Taslak ve kayıt akışı otomatikleştirilir; son içerik seçimi ve X'e rapor göndermek kullanıcı tarafından yapılır.

**X bana e-posta göndermiyorsa uygulama ne yapar?** Otomatik karar algısı yapamaz. Kuyruk ekranından sonucu el ile gir.

**“İşlem yok / ret” nedenini model çözebilir mi?** Hayır. X'in iç moderasyon gerekçelerine erişim yoktur. Model yalnızca kendi arşivindeki metin etiketlerinden örüntü çıkarır.

**E-posta sonucu yanlış kişiye bağlanabilir mi?** Uygulama yalnızca tek olası eşleşmeyi önerir. Etiketi uygulamadan önce kullanıcı onayı ister.

**DM içeriklerini kendisi çekiyor mu?** Hayır. DM metnini ve hesabı kendin eklersin; bu, özel mesaj içeriğini korumak için seçilmiştir.

**AI token'ı dosyada görünüyor mu?** Hayır; Windows Kimlik Bilgisi Kasası'nda tutulur. Fakat bir token'ı harici sağlayıcıya kullanmak o sağlayıcıya bağlanır ve ücret doğurabilir.

**Gönderi metni alınamıyorsa?** Gönderi korunmuş, kaldırılmış veya oEmbed erişimine kapalı olabilir. Metni X'i açıp elle yapıştır.

**E-posta bağlantısı hata veriyor?** Sunucu ve portu, IMAP erişimini, uygulama parolasını ve sağlayıcının app-password desteğini kontrol et.

## 3.3 sürümü: yeni özellikler

### Toplu içe aktarma
**Rapor hazırla → Toplu içe aktar**: bağlantıları (araya başka yazı karışmış olsa da) yapıştır, kategori seç, *Bul, metinleri çek ve kuyruğa ekle* de. Silinmiş/korumalı gönderiler listelenir ama eklenmez; aynı bağlantı ikinci kez eklenmez. İsteğe bağlı AI taslağı seçilirse her gönderi için ayrı taslak istenir. Hiçbir şey X'e gönderilmez.

### Kuyrukta çalışma düzeni
1. Arama kutusuyla kaydı bul. 2. **Aç + açıklamayı kopyala**: gönderi tarayıcıda açılır, açıklama panoya girer. 3. Raporu X'te kendin gönder. 4. **Raporladım** de, sonra X'in kararı gelince **Kabul edildi** / **İşlem yok / ret**. Açıklamayı değiştirmek için çift tıkla veya **Düzenle**.

### Ayarlar
Her sağlayıcının modeli ve adresi ayrı saklanır; anahtar alanını boş bırakırsan kayıtlı anahtar silinmez (silmek için *Bu sağlayıcının anahtarını sil*). Yedekleme zincirini açarsan anahtarı kayıtlı diğer sağlayıcılar sırayla denenir. Gemini 404 verirse model adını güncelle.

### Veri güvenliği
Kayıtlar atomik yazılır; her gün `backups` klasörüne yedek alınır (son 7). Bozuk kayıt dosyası silinmez, `.corrupt-…` kopyası alınır. Beklenmeyen hatalar `error.log` dosyasına yazılır (Ayarlar → Veri klasörünü aç).
