# XAutoRep

X gönderilerini ve DM'leri ayrı akışlarda düzenleyen; rapor açıklaması taslağı, yerel sonuç öğrenmesi ve isteğe bağlı e-posta takibi sunan iPhone ve Windows uygulaması.

**X'e rapor gönderme adımı kullanıcıda kalır.** Uygulama X hesabına giriş yapmaz, toplu/otomatik rapor göndermez ve bir e-postayı doğrulamadan yerel öğrenmeye eklemez.

## İndir

| Platform | İndirme |
| --- | --- |
| Windows PC | [XAutoRep-PC.exe](https://github.com/7zfjmcsjnb-ai/xautorep/releases/latest/download/XAutoRep-PC.exe) |
| iPhone Swift | [İmzasız IPA](https://github.com/7zfjmcsjnb-ai/xautorep/releases/latest/download/XAutoRep-iOS-unsigned.ipa) |

Tüm sürümler: [GitHub Releases](https://github.com/7zfjmcsjnb-ai/xautorep/releases). iOS IPA imzasızdır; cihaza kurulum için Apple geliştirici imzası ve provisioning gerekir.

## Windows sürümü

PC uygulaması sekmeli arayüz, genel bakış, gönderi/DM akışları, rapor kuyruğu, yerel AI öğrenmesi, AI sağlayıcı ayarları, IMAP e-posta takibi, kılavuz ve SSS içerir. Kullanım adımları uygulamadaki **Kılavuz ve SSS** sekmesinde ve [Türkçe kullanım kılavuzunda](docs/USER_GUIDE_TR.md) bulunur.

Windows kuyruğu `%APPDATA%/XAutoRep/workspace.json` içine kaydedilir. AI API anahtarları ve e-posta uygulama parolası Windows Kimlik Bilgisi Kasası'nda tutulur. E-posta içeriği uygulama dışına yüklenmez. AI sağlayıcısına gönderdiğin metin, seçili harici sağlayıcıya iletilir.

### Ücretsiz ve isteğe bağlı AI

- **Ollama yerel model:** [Ollama'yı kur](https://ollama.com/), ardından `ollama pull gemma3:1b` komutuyla modeli indir. Uygulamada sağlayıcıyı “Yerel Ollama” seç ve model adını `gemma3:1b` bırak. İstekler bilgisayarda çalışır; API anahtarı gerekmez. İlk model indirme internet ve disk alanı ister.
- **Ücretsiz katmanı olanlar:** Google Gemini (`gemini-3.8-flash`), Groq, Cerebras, OpenRouter (`:free` modeller), Mistral. Her sağlayıcının modeli/adresi ayrı hatırlanır; **“Başarısız olursa sıradaki sağlayıcıyı dene”** ile anahtarı kayıtlı olanlar sırayla denenir.
- **Diğer sağlayıcılar:** OpenAI, Anthropic, xAI Grok ve OpenAI uyumlu özel adres eklenebilir. Her biri için model ve API anahtarı gerekir; ücret ve ücretsiz kullanım sınırları sağlayıcıya bağlıdır. Sağlayıcılar değişebildiği için güncel model adını kendi panelinden kontrol et.
- Anahtarları Windows kasasına kaydetmek için Ayarlar sekmesindeki alanı kullan. Anahtar `workspace.json` içine yazılmaz. Harici sağlayıcı bağlantısı isteğe bağlıdır; AI kullanmadan da taslak ve kuyruk yönetilebilir.

### E-posta ile karar takibi

1. **E-posta takibi** sekmesinde IMAP sunucusu, port ve adresi gir.
2. Sağlayıcının uygulama parolasını kullan; normal hesap parolanı girme. Gmail için IMAP'i etkinleştirmek ve uygulama parolası oluşturmak gerekebilir. Her sağlayıcı IMAP/app password desteklemez.
3. Uygulama açıkken elle eşitle veya 15 dakikalık kontrolü aç.
4. Tanınan karar metni ve tek olası rapor eşleşmesi listelenir. E-postayı ve raporlanan hesabı kontrol edip **Seçili e-posta sonucunu kayda uygula** düğmesiyle onayla.

IMAP erişimi salt okunurdur: posta gönderilmez veya silinmez. Uygulama yalnızca X/Twitter göndereniyle eşleşen son 60 e-postayı tarar ve e-posta eşleşmesini otomatik olarak öğrenme etiketi yapmaz. X, rapor türüne göre sonuç bildirmeyebilir; bu nedenle gelen e-posta yokluğu ret anlamına gelmez. [X Yardım Merkezi](https://help.x.com/en/safety-and-security/report-a-post) sonuç alıp almayacağını rapor türüne bağlı olarak belirtir.

### Yerel öğrenme

Kuyrukta bir rapora **Kabul edildi** veya **İşlem yok / reddedildi** etiketi girildiğinde yerel Naive Bayes modeli açıklama metni ve kategorilerdeki örüntüleri öğrenir. Yerel AI sekmesi etiket adetlerini ve seçili kayıt için geçmiş örneklere benzerliği gösterir. Model internet kullanmaz; küçük örnekler güvenilir tahmin değildir, ihlal kararı vermez ve X'in gelecekteki kararını garanti etmez. Etiketleri temizleme düğmesi öğrenme etiketlerini siler, rapor kayıtlarını korur.

## 3.3.0 ile gelenler

**Hata düzeltmeleri (PC):** e-posta taramasında çöküş (`decode_header` çakışması), AI anahtarının bulunamaması, boş alan bırakınca kayıtlı anahtarın silinmesi, her sağlayıcıda aynı modelin kalması, arka plan iş parçacığından arayüze güvensiz erişim, eski kayıtlarda `id` yokluğu nedeniyle kuyruğun açılmaması, bozuk `workspace.json`'un sessizce sıfırlanması, CSV formül enjeksiyonu, Gemini anahtarının URL'de gitmesi, DPI/tema bozuklukları, Windows kasası paketleme sorunları, çift tetiklenen release iş akışı.

**Yeni özellikler (PC):**
- **Toplu içe aktar:** karışık metinden tüm gönderi bağlantılarını bulur, herkese açık metinleri (X API/kredi gerektirmeden, resmî oEmbed) çeker, kuyruğa ekler; isteğe bağlı AI taslağı.
- Kuyrukta **arama**, **Düzenle** (açıklama/kategori/hesap), **Aç + açıklamayı kopyala**, **JSON içe aktar**, e-postayı elle eşleştirme.
- Canlı 250 karakter sayacı ve **kısalt** düğmesi; AI “ihlal görünmüyor” derse açıklama kutusuna ret metni yazılmaz.
- TR/EN taslak dili, sağlayıcı yedekleme zinciri, yerel modelden üslup örneği, leave-one-out doğruluk göstergesi.
- Atomik kayıt, günlük otomatik yedek, `error.log` hata günlüğü, kaydırılabilir formlar.

**iPhone:** Panodaki X bağlantısı algılama, bağlantılardan ücretsiz içe aktarma, dosya içe aktarma, 429'da yeniden deneme + sağlayıcı yedekleme, 48 saatlik hatırlatma, geçmişte arama; Gemini varsayılan modeli `gemini-3.8-flash`.

**Windows uyarısı:** exe imzasızdır; SmartScreen “bilinmeyen yayıncı” gösterirse *Ek bilgi → Yine de çalıştır* seç.

## Düz gönderi ve DM

- **Düz gönderi:** `x.com/.../status/...` bağlantısı ekle; herkese açık gönderi metni oEmbed üzerinden alınabilir. Alınamazsa metni kendin yapıştır.
- **DM / konuşma:** Raporlanan hesabı ve ilgili mesajı elle ekle; DM metni otomatik çekilmez. Konuşmayı X'te açıp ilgili mesajı veya hesabı oradan bildir.
- Her iki tür için rapor kategorisini ve açıklamayı kontrol et, sonra kuyruğa ekle. Göndermeyi X'in kendi arayüzünde tamamla.

## Testler

```powershell
python tests/test_core.py pc
python tests/test_gui_smoke.py pc
```

Bu testler her push'ta GitHub Actions'ta da çalışır (`ci.yml`).

## Kaynak koddan çalıştırma

Python 3 kurulu Windows'ta:

```powershell
python -m pip install -r requirements.txt
python pc/xautorep_pc.py
```

Windows EXE ve iOS IPA, `v*` release dalı/etiketi oluşturulduğunda GitHub Actions tarafından ayrı ayrı derlenip Release'e eklenir.

## Sık sorulanlar

**X raporumu neden otomatik kabul/ret etmiyor?** X her rapor türü için sonuç iletmeyebilir. Uygulama e-postada karar ifadesi bulamazsa sonucu “Karar tanınmadı” gösterir; kuyruğa elle sonuç ekleyebilirsin.

**E-posta sonucunu otomatik öğrenciye ekliyor mu?** Hayır. Olası eşleşmeyi ve karar ifadesini gösterir; yanlış eşleşmeyi önlemek için onayını bekler.

**AI açıklamamın kabul edileceğini garanti eder mi?** Hayır. Harici AI yalnızca taslak oluşturur. Yerel AI geçmiş kayıtlarından basit örüntüler çıkarır; X'in denetim kararlarını bilemez.

**Ücretsiz kullanabilir miyim?** PC uygulaması ve Ollama ile yerel AI ücretsiz kullanılabilir. Harici AI, e-posta sağlayıcısı ve model indirmeleri kendi kullanım şartlarına tabidir.

## Lisans

Bu proje henüz lisans dosyası içermiyor.
