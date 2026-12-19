import SwiftUI

struct SettingsView: View {
    @EnvironmentObject private var store: HistoryStore
    @EnvironmentObject private var ai: LocalAI

    @AppStorage("localAI") private var localAI = true
    @AppStorage("fallback") private var fallback = true
    @AppStorage("remind") private var remind = true
    @State private var confirmForget = false
    @AppStorage("lang") private var langRaw = ReportLanguage.tr.rawValue
    @AppStorage("mode") private var mode = "api"
    @AppStorage("provider") private var providerRaw = AIProvider.openai.rawValue

    @State private var confirmClear = false
    @State private var testing = false
    @State private var info: String?

    private var provider: AIProvider { AIProvider(rawValue: providerRaw) ?? .openai }

    private var version: String {
        let v = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "1.0"
        let b = Bundle.main.infoDictionary?["CFBundleVersion"] as? String ?? "1"
        return "\(v) (\(b))"
    }

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    Picker("Mod", selection: $mode) {
                        Text("Otomatik (API)").tag("api")
                        Text("Yönlendir").tag("web")
                    }
                    .pickerStyle(.segmented)
                    Text(mode == "api"
                         ? "Uygulama seçtiğin yapay zekâyı kendi API anahtarınla doğrudan çağırır ve sonucu otomatik ayrıştırır."
                         : "Uygulama prompt'u kopyalayıp seçtiğin yapay zekânın sohbet sayfasını açar. Cevabı kopyalayıp uygulamaya yapıştırırsın, gerisi otomatik ayrıştırılır. API anahtarı gerekmez.")
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                } header: {
                    Text("Çalışma modu")
                }

                Section {
                    Picker("Sağlayıcı", selection: $providerRaw) {
                        ForEach(AIProvider.allCases) { p in
                            Text(p.name).tag(p.rawValue)
                        }
                    }
                    if !provider.freeNote.isEmpty {
                        Text(provider.freeNote)
                            .font(.footnote)
                            .foregroundStyle(.secondary)
                    }
                    if mode == "api" {
                        DefaultsField(title: "Model", placeholder: provider.defaultModel.isEmpty ? "model adı" : provider.defaultModel, key: provider.modelKey)
                            .id(provider.modelKey)
                        if provider.isOpenAICompatible {
                            DefaultsField(title: "Adres", placeholder: provider.defaultBase.isEmpty ? "https://.../v1" : provider.defaultBase, key: provider.baseKey)
                                .id(provider.baseKey)
                        }
                        SecretField(title: "API anahtarı", account: provider.keyAccount)
                            .id(provider.keyAccount)
                        Button {
                            testAI()
                        } label: {
                            if testing {
                                ProgressView()
                            } else {
                                Label("Bağlantıyı test et", systemImage: "bolt.horizontal")
                            }
                        }
                        .disabled(testing)
                    }
                } header: {
                    Text("Yapay zekâ sağlayıcısı")
                } footer: {
                    Text("Anahtarlar yalnızca bu cihazın Keychain'inde saklanır. Model adları zamanla değişir; hata alırsan sağlayıcının güncel model adını yaz.")
                }

                Section {
                    SecretField(title: "Bearer token", account: "key.xapi")
                    Button {
                        testX()
                    } label: {
                        Label("X API'yi test et", systemImage: "bolt.horizontal")
                    }
                    .disabled(testing)
                } header: {
                    Text("X API (tweet çekme)")
                } footer: {
                    Text("Hesabın tweetlerini çekmek için X Developer hesabından alınmış, okuma izni olan bir Bearer token gerekir; okuma erişimi ücretli plana bağlı olabilir. Tek tweet için token şart değil: yoksa herkese açık oEmbed kullanılır.")
                }

                Section {
                    Toggle("Kendi zekâmı kullan ve öğren", isOn: $localAI)
                    if localAI {
                        HStack {
                            Text("Sonucu girilmiş rapor")
                            Spacer()
                            Text("\(ai.labeled.count)").foregroundStyle(.secondary)
                        }
                        HStack {
                            Text("Kabul / ret")
                            Spacer()
                            Text("\(ai.model.accepted) / \(ai.model.rejected)").foregroundStyle(.secondary)
                        }
                        HStack {
                            Text("Tahmin doğruluğu")
                            Spacer()
                            if let acc = ai.accuracy {
                                Text("%\(Int(acc * 100))").foregroundStyle(.secondary)
                            } else {
                                Text("Veri yetersiz").foregroundStyle(.secondary)
                            }
                        }
                        Button("Öğrenme verisini sil", role: .destructive) {
                            confirmForget = true
                        }
                        .disabled(ai.labeled.isEmpty)
                    }
                } header: {
                    Text("Rapor Zekâsı")
                } footer: {
                    Text("Sıra sekmesinde bir raporun sonucunu (X kabul etti / reddetti) girdikçe cihazdaki küçük model öğrenir: yeni tweetler için kabul şansı gösterir, benzer kabul edilmiş açıklamalardan öneri yazar ve en az 2 kabul + 2 ret sonucu olunca tahmin etmeye başlar. Model cihazda çalışır, hiçbir yere gönderilmez. Ancak açıkken, geçmişteki başarılı/başarısız açıklama örnekleri seçtiğin yapay zekâ sağlayıcısına prompt içinde gider.")
                }

                Section {
                    Toggle("Hata olursa diğer sağlayıcıları dene", isOn: $fallback)
                    Toggle("Sonuç hatırlatıcısı (48 saat sonra)", isOn: $remind)
                } header: {
                    Text("Otomasyon")
                } footer: {
                    Text("Yedek: seçtiğin sağlayıcı hata verir ya da kotası dolarsa, anahtarını girdiğin diğer sağlayıcılara otomatik geçilir (kota hatasında önce bekleyip tekrar dener). Hatırlatıcı: raporladım dediğin kayıtlar için sonucu girmeni hatırlatır; böylece Rapor Zekâsı öğrenir.")
                }

                Section("Ücretsiz kullanım rehberi") {
                    Label("Tek tweet: ücretsiz (herkese açık oEmbed)", systemImage: "checkmark.circle")
                    Label("Çok tweet: Hesap sekmesinde linkleri yapıştır veya Arşiv'den dosya içe aktar", systemImage: "link.badge.plus")
                    Label("Yapay zekâ: Gemini, Groq, Cerebras ücretsiz kota; OpenRouter'da :free modeller", systemImage: "sparkles")
                    Label("API anahtarı istemiyorsan Yönlendir modu: ChatGPT/Claude/Grok sohbetini kullanır", systemImage: "arrow.triangle.branch")
                    Label("Hesap tweetlerini otomatik toplu çekmek X API kredisi ister (ücretli)", systemImage: "creditcard")
                }

                Section("Rapor dili") {
                    Picker("Açıklama dili", selection: $langRaw) {
                        ForEach(ReportLanguage.allCases) { l in
                            Text(l.label).tag(l.rawValue)
                        }
                    }
                    .pickerStyle(.segmented)
                }

                Section("Raporlamadan önce") {
                    Label("Tweeti kendin açıp oku", systemImage: "eye")
                    Label("Alıntı ve linkin gerçek olduğunu doğrula", systemImage: "checkmark.shield")
                    Label("Yalnızca gerçekten kurallara aykırı içeriği raporla", systemImage: "hand.raised")
                    Label("Açıklamayı kısa ve olgusal tut", systemImage: "text.alignleft")
                }

                Section("Veri") {
                    Button("Rapor sırasını sil", role: .destructive) {
                        confirmClear = true
                    }
                    .disabled(store.items.isEmpty)
                }

                Section("Hakkında") {
                    HStack {
                        Text("Sürüm")
                        Spacer()
                        Text(version).foregroundStyle(.secondary)
                    }
                    Text("Uygulama rapor göndermez; hazırlanan metni kopyalayıp tweeti açar, göndermeyi sen yaparsın. Ağ istekleri yalnızca seçtiğin yapay zekâ sağlayıcısına ve X'e gider.")
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                }
            }
            .scrollContentBackground(.hidden)
            .background(AppBackground())
            .navigationTitle("Ayarlar")
            .alert("Tüm rapor sırası silinsin mi?", isPresented: $confirmClear) {
                Button("Sil", role: .destructive) { store.clear() }
                Button("Vazgeç", role: .cancel) {}
            }
            .errorAlert($info, title: "Sonuç")
            .confirmationDialog("Girilen tüm sonuçlar silinsin mi? Zekâ sıfırdan öğrenmeye başlar.", isPresented: $confirmForget, titleVisibility: .visible) {
                Button("Sonuçları sil", role: .destructive) { store.clearOutcomes() }
                Button("Vazgeç", role: .cancel) {}
            }
        }
    }

    private func testAI() {
        testing = true
        let p = provider
        Task {
            do {
                let r = try await AIClient.complete(provider: p, system: "", user: "Sadece 'tamam' yaz.")
                info = "Bağlantı başarılı. Yanıt: \(r.prefix(60))"
            } catch {
                info = "Hata: \(error.localizedDescription)"
            }
            testing = false
        }
    }

    private func testX() {
        testing = true
        Task {
            do {
                let name = try await XClient.testToken()
                info = "X API çalışıyor (\(name))."
            } catch {
                info = "Hata: \(error.localizedDescription)"
            }
            testing = false
        }
    }
}
