import SwiftUI

@main
struct ReportHelperApp: App {
    var body: some Scene {
        WindowGroup { ContentView() }
    }
}

// MARK: - Grok'u hazır prompt ile açar (X uygulaması kuruluysa içinde açılır)
func openGrok(_ prompt: String) {
    var comps = URLComponents(string: "https://x.com/i/grok")!
    comps.queryItems = [URLQueryItem(name: "text", value: prompt)]
    if let url = comps.url { UIApplication.shared.open(url) }
}

struct ContentView: View {
    var body: some View {
        TabView {
            UserTab()
                .tabItem { Label("Kullanıcı", systemImage: "person.text.rectangle") }
            TweetTab()
                .tabItem { Label("Tweet URL", systemImage: "link") }
        }
    }
}

// MARK: - 1) Kullanıcı adı -> Grok tweet taraması
struct UserTab: View {
    @State private var username = ""
    @State private var reply = ""

    var cleanName: String {
        username.trimmingCharacters(in: .whitespaces).replacingOccurrences(of: "@", with: "")
    }

    var body: some View {
        NavigationStack {
            Form {
                Section("Kullanıcı adı") {
                    TextField("@kullaniciadi", text: $username)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                }
                Section {
                    Button("Grok'a sor") {
                        openGrok("""
                        @\(cleanName) kullanıcısının herkese açık tweetlerini incele. \
                        Küfür, tehdit, ırkçılık, nefret söylemi veya taciz içerenleri bul. \
                        Her biri için: tweet linki, kısa alıntı, X rapor kategorisi \
                        (Nefret dolu davranış / Taciz / Şiddet içeren konuşma / vb.) ve \
                        en fazla 250 karakterlik Türkçe rapor açıklaması yaz.
                        """)
                    }
                    .disabled(cleanName.isEmpty)
                }
                Section("Grok'un cevabını yapıştır") {
                    TextEditor(text: $reply).frame(minHeight: 200)
                    Button("Kopyala") { UIPasteboard.general.string = reply }
                }
            }
            .navigationTitle("Tweet Tarama")
        }
    }
}

// MARK: - 2) Tweet URL -> kategori + 250 karakterlik açıklama
struct TweetTab: View {
    @State private var tweetURL = ""
    @State private var description = ""

    var body: some View {
        NavigationStack {
            Form {
                Section("Tweet linki") {
                    TextField("https://x.com/.../status/...", text: $tweetURL)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                        .keyboardType(.URL)
                    Button("Rapor açıklaması iste") {
                        openGrok("""
                        Şu tweeti incele: \(tweetURL)
                        X'in rapor kategorilerinden en uygun olanı söyle ve rapor \
                        açıklama alanına yazılacak, en fazla 250 karakterlik, \
                        net ve olgusal bir Türkçe metin yaz.
                        """)
                    }
                    .disabled(tweetURL.isEmpty)
                }
                Section("Açıklama (\(description.count)/250)") {
                    TextEditor(text: $description).frame(minHeight: 120)
                    if description.count > 250 {
                        Text("250 karakteri aşıyor, kısalt.").foregroundStyle(.red)
                    }
                    Button("Kopyala") { UIPasteboard.general.string = description }
                }
            }
            .navigationTitle("Rapor Açıklaması")
        }
    }
}
