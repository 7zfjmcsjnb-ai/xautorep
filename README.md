# XAutoRep

XAutoRep, X gönderilerini inceleyip rapor açıklaması hazırlamaya ve kişisel rapor sıranı yönetmeye yardımcı olan ücretsiz bir araçtır. iPhone uygulaması ile Windows PC uygulaması birbirinden bağımsızdır.

> Uygulama X'e rapor göndermez. Her gönderiyi kullanıcı inceler, son kararı verir ve raporu X'in kendi arayüzünden yollar. Toplu raporlama veya otomatik gönderim yoktur.

## Sürümler

| Sürüm | Durum | Kullanım |
| --- | --- | --- |
| iPhone / SwiftUI | `sources/` | XcodeGen ile iOS uygulaması oluşturulur. |
| Windows / PC | `pc/xautorep_pc.py` | Python 3 ile çalışır; bağımlılık kurmadan, Windows'un Tk arayüzünü kullanır. |

Windows'ta kaynak koddan başlatmak için Python 3 kurup `python pc/xautorep_pc.py` çalıştır. Hazır `.exe`, [GitHub Releases](https://github.com/7zfjmcsjnb-ai/xautorep/releases) sayfasında bulunur.

## Ücretsiz seçenekler

- **Tweet metnini alma:** Herkese açık tek gönderide Twitter/X oEmbed servisi kullanılır; X API anahtarı gerekmez. Bu servis her gönderiyi sunmayabilir. PC uygulamasında metni elle yapıştırma seçeneği de var.
- **Yapay zekâ:** PC'de [Ollama](https://ollama.com/) ve yerel bir model (ör. `gemma3:1b`) kullanabilirsin. Ollama'yı kurduktan sonra `ollama pull gemma3:1b` ile modeli indir ve uygulamadaki model alanına `gemma3:1b` yaz. Yerel kullanım için API anahtarı veya kullanım ücreti yoktur; model indirmek disk alanı ve internet gerektirir.
- **Başka ücretsiz yol:** Metni ChatGPT, Gemini veya başka bir sohbet aracına kendin kopyalayabilirsin. Ücretsiz kullanım sınırları sağlayıcıya göre değişir; bu uygulama o hesapları veya ücretsiz erişimi garanti etmez.
- **X API:** Hesap zaman çizelgesi tarama ve bazı ek veriler X API erişimi ister. X'in erişim planı değişebilir ve ücretsiz olmayabilir. PC sürümündeki temel tek gönderi akışı bu anahtara bağlı değildir.
- **iPhone:** Uygulamada API anahtarlı AI veya web/yapıştırma akışı vardır. AI ve X erişim ücretleri ilgili sağlayıcıya aittir.

## Veriler ve gizlilik

Windows kuyruğu bu bilgisayarda `%APPDATA%/XAutoRep/queue.json` içinde tutulur. Dışa aktarma JSON veya CSV oluşturur. Yerel Ollama seçeneğinde metin bilgisayarda işlenir. Gönderiyi çekmek için yalnızca herkese açık oEmbed isteği yapılır. iPhone uygulamasının geçmişi cihazda saklanır; ayarlara girilen AI anahtarları iOS Keychain'de kalır. Harici AI hizmetine gönderdiğin içeriğin gizlilik koşulları o hizmete aittir.

## Yayınlar

`v*` biçimindeki bir Git etiketi, ayrı Windows ve iOS derlemeleri hazırlar. Windows çıktısı bağımsız `.exe` dosyasıdır. iOS çıktısı imzasız IPA'dır; cihazına kurmak için Apple geliştirici imzası/provisioning gerekir. Kaynak kod ve XcodeGen projesi de repoda bulunur.

## Lisans

Bu proje henüz lisans dosyası içermiyor. Kodun paylaşım ve yeniden kullanım şartlarını belirlemek için bir açık kaynak lisansı eklenmesi önerilir.
