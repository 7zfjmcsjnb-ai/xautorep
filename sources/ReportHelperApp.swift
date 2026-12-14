import SwiftUI
import UIKit

// MARK: - App

@main
struct ReportHelperApp: App {
    @StateObject private var store = HistoryStore()

    var body: some Scene {
        WindowGroup {
            ContentView()
                .environmentObject(store)
        }
    }
}

struct ContentView: View {
    var body: some View {
        TabView {
            ScanView()
                .tabItem { Label("Tarama", systemImage: "person.text.rectangle") }
            TweetView()
                .tabItem { Label("Tweet", systemImage: "link") }
            HistoryView()
                .tabItem { Label("Geçmiş", systemImage: "clock.arrow.circlepath") }
            SettingsView()
                .tabItem { Label("Ayarlar", systemImage: "gearshape") }
        }
        .tint(.indigo)
    }
}

// MARK: - Modeller

enum ReportLanguage: String, CaseIterable, Identifiable {
    case tr, en
    var id: String { rawValue }
    var label: String { self == .tr ? "Türkçe" : "English" }
    var promptName: String { self == .tr ? "Türkçe" : "İngilizce" }
}

enum ReportCategory: String, CaseIterable, Identifiable, Codable {
    case hateful = "Nefret dolu davranış"
    case harassment = "Taciz"
    case violent = "Şiddet içeren konuşma"
    case spam = "Spam"
    case other = "Diğer"

    var id: String { rawValue }

    var icon: String {
        switch self {
        case .hateful: return "hand.raised.fill"
        case .harassment: return "exclamationmark.bubble.fill"
        case .violent: return "flame.fill"
        case .spam: return "tray.full.fill"
        case .other: return "ellipsis.circle.fill"
        }
    }
}

enum ScanTopic: String, CaseIterable, Identifiable {
    case profanity = "Küfür / hakaret"
    case threat = "Tehdit"
    case racism = "Irkçılık"
    case hate = "Nefret söylemi"
    case harassment = "Taciz"

    var id: String { rawValue }
}

struct ReportItem: Identifiable, Codable, Equatable {
    var id = UUID()
    var tweetURL: String
    var category: ReportCategory
    var text: String
    var date = Date()
    var done = false
}

// MARK: - Geçmiş deposu (UserDefaults)

final class HistoryStore: ObservableObject {
    @Published var items: [ReportItem] = [] {
        didSet { save() }
    }

    private let key = "report_history_v2"

    init() {
        load()
    }

    func add(url: String, category: ReportCategory, text: String) {
        items.insert(ReportItem(tweetURL: url, category: category, text: text), at: 0)
    }

    func toggle(_ id: UUID) {
        guard let i = items.firstIndex(where: { $0.id == id }) else { return }
        items[i].done.toggle()
    }

    func delete(_ id: UUID) {
        items.removeAll { $0.id == id }
    }

    func clear() {
        items.removeAll()
    }

    private func save() {
        if let data = try? JSONEncoder().encode(items) {
            UserDefaults.standard.set(data, forKey: key)
        }
    }

    private func load() {
        guard let data = UserDefaults.standard.data(forKey: key),
              let decoded = try? JSONDecoder().decode([ReportItem].self, from: data) else { return }
        items = decoded
    }
}

// MARK: - Yardımcılar

enum Haptics {
    static func success() {
        UINotificationFeedbackGenerator().notificationOccurred(.success)
    }
    static func tap() {
        UIImpactFeedbackGenerator(style: .light).impactOccurred()
    }
}

func copyToClipboard(_ text: String) {
    UIPasteboard.general.string = text
    Haptics.success()
}

extension String {
    /// Kelime sınırından keserek verilen karakter sınırına kısaltır.
    func shortened(to limit: Int) -> String {
        guard count > limit else { return self }
        let cut = String(prefix(limit - 1))
        if let idx = cut.lastIndex(of: " "),
           cut.distance(from: cut.startIndex, to: idx) > limit / 2 {
            return String(cut[..<idx]) + "…"
        }
        return cut + "…"
    }
}

/// Tweet linkini doğrular ve takip parametrelerini (?s=20 vb.) temizler.
func cleanTweetURL(_ raw: String) -> String? {
    let trimmed = raw.trimmingCharacters(in: .whitespacesAndNewlines)
    guard var comps = URLComponents(string: trimmed),
          let host = comps.host?.lowercased() else { return nil }
    let hosts = ["x.com", "www.x.com", "twitter.com", "www.twitter.com", "mobile.twitter.com"]
    guard hosts.contains(host), comps.path.contains("/status/") else { return nil }
    comps.query = nil
    comps.fragment = nil
    return comps.url?.absoluteString
}

enum Grok {
    /// Prompt'u panoya kopyalar (yedek olarak) ve hazır metinle Grok'u açar.
    static func open(prompt: String) {
        UIPasteboard.general.string = prompt
        Haptics.success()
        let encoded = prompt.addingPercentEncoding(withAllowedCharacters: .alphanumerics) ?? ""
        var comps = URLComponents(string: "https://x.com/i/grok")!
        comps.percentEncodedQuery = "text=" + encoded
        if let url = comps.url {
            UIApplication.shared.open(url)
        }
    }
}

enum PromptBuilder {
    static func userScan(username: String, topics: Set<ScanTopic>, count: Int, lang: ReportLanguage) -> String {
        let topicList = ScanTopic.allCases
            .filter { topics.contains($0) }
            .map { $0.rawValue.lowercased() }
            .joined(separator: ", ")
        return """
        @\(username) kullanıcısının herkese açık son \(count) tweetini incele. \
        Yalnızca şunları içerenleri bul: \(topicList). \
        Her biri için şunları yaz: tweet linki, kısa alıntı, X rapor kategorisi \
        (Nefret dolu davranış / Taciz / Şiddet içeren konuşma / vb.) ve en fazla 250 karakterlik \
        \(lang.promptName) rapor açıklaması. \
        ÖNEMLİ: Var olmayan tweet, link veya alıntı UYDURMA. Emin olmadığın tweeti listeleme. \
        Uygun tweet bulamazsan sadece "Bulunamadı" yaz.
        """
    }

    static func tweet(url: String, category: ReportCategory, lang: ReportLanguage) -> String {
        return """
        Şu tweeti incele: \(url)
        Seçtiğim rapor kategorisi: \(category.rawValue). Tweet bu kategoriye gerçekten uyuyorsa, \
        rapor açıklama alanına yazılacak, en fazla 250 karakterlik, net ve olgusal bir \
        \(lang.promptName) metin yaz. Uymuyorsa bunu açıkça belirt ve en uygun kategoriyi söyle. \
        Tweeti göremiyorsan uydurma, göremediğini söyle.
        """
    }
}

// MARK: - Görünüm bileşenleri

struct AppBackground: View {
    @Environment(\.colorScheme) private var scheme

    var body: some View {
        LinearGradient(
            colors: scheme == .dark
                ? [Color(red: 0.05, green: 0.07, blue: 0.15), Color(red: 0.11, green: 0.06, blue: 0.20)]
                : [Color(red: 0.92, green: 0.95, blue: 1.0), Color(red: 0.97, green: 0.93, blue: 1.0)],
            startPoint: .topLeading,
            endPoint: .bottomTrailing
        )
        .ignoresSafeArea()
    }
}

struct Card<Content: View>: View {
    let title: String
    let icon: String
    let content: Content

    init(_ title: String, icon: String, @ViewBuilder content: () -> Content) {
        self.title = title
        self.icon = icon
        self.content = content()
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            Label(title, systemImage: icon)
                .font(.subheadline.weight(.semibold))
                .foregroundStyle(.secondary)
            content
        }
        .padding(16)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 20, style: .continuous))
    }
}

struct HeroHeader: View {
    let icon: String
    let title: String
    let subtitle: String

    var body: some View {
        HStack(spacing: 14) {
            Image(systemName: icon)
                .font(.system(size: 26, weight: .semibold))
                .foregroundStyle(.white)
                .frame(width: 54, height: 54)
                .background(
                    LinearGradient(colors: [.indigo, .purple], startPoint: .topLeading, endPoint: .bottomTrailing),
                    in: RoundedRectangle(cornerRadius: 16, style: .continuous)
                )
            VStack(alignment: .leading, spacing: 2) {
                Text(title).font(.title3.weight(.bold))
                Text(subtitle).font(.footnote).foregroundStyle(.secondary)
            }
            Spacer(minLength: 0)
        }
        .padding(.horizontal, 4)
    }
}

struct PrimaryButtonStyle: ButtonStyle {
    @Environment(\.isEnabled) private var enabled

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.headline)
            .foregroundStyle(.white)
            .frame(maxWidth: .infinity)
            .padding(.vertical, 14)
            .background(
                LinearGradient(colors: [.indigo, .purple], startPoint: .leading, endPoint: .trailing),
                in: RoundedRectangle(cornerRadius: 14, style: .continuous)
            )
            .opacity(enabled ? (configuration.isPressed ? 0.85 : 1) : 0.4)
            .scaleEffect(configuration.isPressed ? 0.98 : 1)
    }
}

struct SecondaryButtonStyle: ButtonStyle {
    @Environment(\.isEnabled) private var enabled

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.subheadline.weight(.semibold))
            .foregroundStyle(Color.indigo)
            .frame(maxWidth: .infinity)
            .padding(.vertical, 11)
            .background(Color.indigo.opacity(0.12), in: RoundedRectangle(cornerRadius: 12, style: .continuous))
            .opacity(enabled ? (configuration.isPressed ? 0.7 : 1) : 0.4)
    }
}

struct Chip: View {
    let title: String
    let selected: Bool
    let action: () -> Void

    var body: some View {
        Button {
            Haptics.tap()
            action()
        } label: {
            HStack(spacing: 5) {
                if selected {
                    Image(systemName: "checkmark").font(.caption.weight(.bold))
                }
                Text(title)
                    .font(.subheadline.weight(.medium))
                    .lineLimit(1)
                    .minimumScaleFactor(0.8)
            }
            .padding(.horizontal, 10)
            .padding(.vertical, 9)
            .frame(maxWidth: .infinity)
            .background(selected ? Color.indigo : Color(.secondarySystemBackground), in: Capsule())
            .foregroundStyle(selected ? Color.white : Color.primary)
        }
        .buttonStyle(.plain)
    }
}

struct CounterRing: View {
    let count: Int
    let limit: Int

    private var progress: Double { min(Double(count) / Double(limit), 1) }
    private var color: Color {
        if count > limit { return .red }
        if count > limit - 30 { return .orange }
        return .green
    }

    var body: some View {
        ZStack {
            Circle().stroke(color.opacity(0.2), lineWidth: 4)
            Circle()
                .trim(from: 0, to: progress)
                .stroke(color, style: StrokeStyle(lineWidth: 4, lineCap: .round))
                .rotationEffect(.degrees(-90))
            Text("\(limit - count)")
                .font(.caption2.monospacedDigit().weight(.semibold))
                .foregroundStyle(color)
        }
        .frame(width: 38, height: 38)
        .animation(.easeOut(duration: 0.2), value: count)
    }
}

struct InputBox: ViewModifier {
    func body(content: Content) -> some View {
        content
            .padding(12)
            .background(Color(.secondarySystemBackground), in: RoundedRectangle(cornerRadius: 12, style: .continuous))
    }
}

extension View {
    func inputBox() -> some View { modifier(InputBox()) }

    func toast(_ message: Binding<String?>) -> some View {
        modifier(ToastModifier(message: message))
    }
}

struct ToastModifier: ViewModifier {
    @Binding var message: String?

    func body(content: Content) -> some View {
        content
            .overlay(alignment: .bottom) {
                if let text = message {
                    Text(text)
                        .font(.subheadline.weight(.semibold))
                        .padding(.horizontal, 16)
                        .padding(.vertical, 10)
                        .background(.ultraThinMaterial, in: Capsule())
                        .overlay(Capsule().stroke(Color.primary.opacity(0.1)))
                        .padding(.bottom, 20)
                        .transition(.move(edge: .bottom).combined(with: .opacity))
                        .task(id: text) {
                            try? await Task.sleep(nanoseconds: 1_800_000_000)
                            withAnimation { message = nil }
                        }
                }
            }
            .animation(.spring(), value: message)
    }
}

// MARK: - 1) Kullanıcı taraması

struct ScanView: View {
    @AppStorage("lang") private var langRaw = ReportLanguage.tr.rawValue
    @AppStorage("scanCount") private var scanCount = 20

    @State private var username = ""
    @State private var topics: Set<ScanTopic> = Set(ScanTopic.allCases)
    @State private var reply = ""
    @State private var toast: String?

    private var lang: ReportLanguage { ReportLanguage(rawValue: langRaw) ?? .tr }

    private var cleanName: String {
        username
            .trimmingCharacters(in: .whitespacesAndNewlines)
            .replacingOccurrences(of: "@", with: "")
    }

    private var canSend: Bool { !cleanName.isEmpty && !topics.isEmpty }

    private var prompt: String {
        PromptBuilder.userScan(username: cleanName, topics: topics, count: scanCount, lang: lang)
    }

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(spacing: 16) {
                    HeroHeader(
                        icon: "person.text.rectangle",
                        title: "Hesap taraması",
                        subtitle: "Grok ile ihlal içeren tweetleri bul"
                    )

                    Card("Hesap", icon: "at") {
                        HStack(spacing: 8) {
                            Text("@").foregroundStyle(.secondary)
                            TextField("kullaniciadi", text: $username)
                                .textInputAutocapitalization(.never)
                                .autocorrectionDisabled()
                        }
                        .inputBox()
                    }

                    Card("Aranacak içerik", icon: "magnifyingglass") {
                        LazyVGrid(columns: [GridItem(.adaptive(minimum: 130), spacing: 8)], spacing: 8) {
                            ForEach(ScanTopic.allCases) { topic in
                                Chip(title: topic.rawValue, selected: topics.contains(topic)) {
                                    if topics.contains(topic) {
                                        topics.remove(topic)
                                    } else {
                                        topics.insert(topic)
                                    }
                                }
                            }
                        }
                        Text("Taranacak tweet sayısı")
                            .font(.footnote)
                            .foregroundStyle(.secondary)
                        Picker("Tweet sayısı", selection: $scanCount) {
                            ForEach([10, 20, 50, 100], id: \.self) { n in
                                Text("\(n)").tag(n)
                            }
                        }
                        .pickerStyle(.segmented)
                    }

                    VStack(spacing: 10) {
                        Button {
                            Grok.open(prompt: prompt)
                            toast = "Prompt kopyalandı, Grok açılıyor"
                        } label: {
                            Label("Grok'a sor", systemImage: "sparkles")
                        }
                        .buttonStyle(PrimaryButtonStyle())
                        .disabled(!canSend)

                        Button {
                            copyToClipboard(prompt)
                            toast = "Prompt kopyalandı"
                        } label: {
                            Label("Sadece prompt'u kopyala", systemImage: "doc.on.doc")
                        }
                        .buttonStyle(SecondaryButtonStyle())
                        .disabled(!canSend)
                    }

                    Card("Grok'un cevabı", icon: "text.bubble") {
                        TextEditor(text: $reply)
                            .scrollContentBackground(.hidden)
                            .frame(minHeight: 180)
                            .inputBox()
                        HStack(spacing: 8) {
                            Button {
                                reply = UIPasteboard.general.string ?? ""
                                toast = "Yapıştırıldı"
                            } label: {
                                Label("Yapıştır", systemImage: "doc.on.clipboard")
                            }
                            .buttonStyle(SecondaryButtonStyle())

                            Button {
                                copyToClipboard(reply)
                                toast = "Kopyalandı"
                            } label: {
                                Label("Kopyala", systemImage: "doc.on.doc")
                            }
                            .buttonStyle(SecondaryButtonStyle())
                            .disabled(reply.isEmpty)

                            Button {
                                reply = ""
                            } label: {
                                Image(systemName: "trash")
                            }
                            .buttonStyle(SecondaryButtonStyle())
                            .frame(width: 56)
                            .disabled(reply.isEmpty)
                        }
                    }

                    Text("Grok bazen tweet veya alıntı uydurabilir. Raporlamadan önce her tweeti kendin aç ve kontrol et.")
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                        .multilineTextAlignment(.center)
                        .padding(.horizontal, 8)
                }
                .padding(16)
            }
            .scrollDismissesKeyboard(.interactively)
            .background(AppBackground())
            .navigationTitle("Tarama")
            .toast($toast)
        }
    }
}

// MARK: - 2) Tek tweet

struct TweetView: View {
    @EnvironmentObject private var store: HistoryStore
    @AppStorage("lang") private var langRaw = ReportLanguage.tr.rawValue

    @State private var urlText = ""
    @State private var category: ReportCategory = .harassment
    @State private var description = ""
    @State private var toast: String?

    private let limit = 250

    private var lang: ReportLanguage { ReportLanguage(rawValue: langRaw) ?? .tr }
    private var cleanURL: String? { cleanTweetURL(urlText) }
    private var hasInput: Bool { !urlText.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(spacing: 16) {
                    HeroHeader(
                        icon: "link",
                        title: "Tweet raporu",
                        subtitle: "Kategori seç, açıklamayı hazırla"
                    )

                    Card("Tweet linki", icon: "link") {
                        HStack(spacing: 8) {
                            TextField("https://x.com/.../status/...", text: $urlText)
                                .textInputAutocapitalization(.never)
                                .autocorrectionDisabled()
                                .keyboardType(.URL)
                            if hasInput {
                                Image(systemName: cleanURL != nil ? "checkmark.seal.fill" : "xmark.octagon.fill")
                                    .foregroundStyle(cleanURL != nil ? Color.green : Color.red)
                            }
                            Button {
                                urlText = UIPasteboard.general.string ?? ""
                            } label: {
                                Image(systemName: "doc.on.clipboard")
                            }
                        }
                        .inputBox()

                        if hasInput && cleanURL == nil {
                            Text("Geçerli bir x.com/.../status/... linki gir.")
                                .font(.footnote)
                                .foregroundStyle(.red)
                        }
                    }

                    Card("Rapor kategorisi", icon: "tag") {
                        LazyVGrid(columns: [GridItem(.adaptive(minimum: 150), spacing: 8)], spacing: 8) {
                            ForEach(ReportCategory.allCases) { cat in
                                Chip(title: cat.rawValue, selected: category == cat) {
                                    category = cat
                                }
                            }
                        }
                    }

                    Button {
                        if let u = cleanURL {
                            Grok.open(prompt: PromptBuilder.tweet(url: u, category: category, lang: lang))
                            toast = "Prompt kopyalandı, Grok açılıyor"
                        }
                    } label: {
                        Label("Grok'tan açıklama iste", systemImage: "sparkles")
                    }
                    .buttonStyle(PrimaryButtonStyle())
                    .disabled(cleanURL == nil)

                    Card("Rapor açıklaması", icon: "text.alignleft") {
                        TextEditor(text: $description)
                            .scrollContentBackground(.hidden)
                            .frame(minHeight: 130)
                            .inputBox()

                        HStack {
                            CounterRing(count: description.count, limit: limit)
                            Text(description.count > limit
                                 ? "\(description.count - limit) karakter fazla"
                                 : "\(description.count)/\(limit)")
                                .font(.footnote)
                                .foregroundStyle(description.count > limit ? Color.red : Color.secondary)
                            Spacer()
                            if description.count > limit {
                                Button {
                                    description = description.shortened(to: limit)
                                    toast = "250 karaktere kısaltıldı"
                                } label: {
                                    Label("Kısalt", systemImage: "scissors")
                                }
                                .buttonStyle(SecondaryButtonStyle())
                                .frame(width: 110)
                            }
                        }

                        HStack(spacing: 8) {
                            Button {
                                description = UIPasteboard.general.string ?? ""
                                toast = "Yapıştırıldı"
                            } label: {
                                Label("Yapıştır", systemImage: "doc.on.clipboard")
                            }
                            .buttonStyle(SecondaryButtonStyle())

                            Button {
                                copyToClipboard(description)
                                toast = "Kopyalandı"
                            } label: {
                                Label("Kopyala", systemImage: "doc.on.doc")
                            }
                            .buttonStyle(SecondaryButtonStyle())
                            .disabled(description.isEmpty)
                        }

                        Button {
                            if let u = cleanURL {
                                store.add(url: u, category: category, text: description)
                                Haptics.success()
                                toast = "Geçmişe kaydedildi"
                            }
                        } label: {
                            Label("Geçmişe kaydet", systemImage: "tray.and.arrow.down")
                        }
                        .buttonStyle(SecondaryButtonStyle())
                        .disabled(cleanURL == nil || description.isEmpty)

                        if let u = cleanURL, let url = URL(string: u) {
                            Button {
                                UIApplication.shared.open(url)
                            } label: {
                                Label("Tweeti aç", systemImage: "arrow.up.right.square")
                            }
                            .buttonStyle(SecondaryButtonStyle())
                        }
                    }
                }
                .padding(16)
            }
            .scrollDismissesKeyboard(.interactively)
            .background(AppBackground())
            .navigationTitle("Tweet")
            .toast($toast)
        }
    }
}

// MARK: - 3) Geçmiş

struct HistoryView: View {
    enum Filter: String, CaseIterable, Identifiable {
        case all = "Hepsi"
        case pending = "Bekleyen"
        case done = "Raporlandı"
        var id: String { rawValue }
    }

    @EnvironmentObject private var store: HistoryStore
    @State private var filter: Filter = .all
    @State private var toast: String?

    private var filtered: [ReportItem] {
        switch filter {
        case .all: return store.items
        case .pending: return store.items.filter { !$0.done }
        case .done: return store.items.filter { $0.done }
        }
    }

    private var exportText: String {
        store.items.map { "\($0.tweetURL)\n\($0.category.rawValue)\n\($0.text)" }
            .joined(separator: "\n\n")
    }

    var body: some View {
        NavigationStack {
            VStack(spacing: 12) {
                Picker("Filtre", selection: $filter) {
                    ForEach(Filter.allCases) { f in
                        Text(f.rawValue).tag(f)
                    }
                }
                .pickerStyle(.segmented)
                .padding(.horizontal, 16)
                .padding(.top, 8)

                if filtered.isEmpty {
                    VStack(spacing: 10) {
                        Spacer()
                        Image(systemName: "tray")
                            .font(.system(size: 44))
                            .foregroundStyle(.secondary)
                        Text("Burada henüz bir şey yok")
                            .font(.headline)
                        Text("Tweet sekmesinde hazırladığın açıklamaları\n“Geçmişe kaydet” ile buraya ekleyebilirsin.")
                            .font(.footnote)
                            .multilineTextAlignment(.center)
                            .foregroundStyle(.secondary)
                        Spacer()
                    }
                    .frame(maxWidth: .infinity)
                } else {
                    List {
                        ForEach(filtered) { item in
                            HistoryRow(item: item)
                                .listRowBackground(Color.clear)
                                .listRowSeparator(.hidden)
                                .swipeActions(edge: .trailing) {
                                    Button(role: .destructive) {
                                        store.delete(item.id)
                                    } label: {
                                        Label("Sil", systemImage: "trash")
                                    }
                                }
                                .swipeActions(edge: .leading) {
                                    Button {
                                        store.toggle(item.id)
                                    } label: {
                                        Label(item.done ? "Bekliyor" : "Raporlandı",
                                              systemImage: item.done ? "arrow.uturn.backward" : "checkmark")
                                    }
                                    .tint(.green)
                                }
                                .contextMenu {
                                    Button {
                                        copyToClipboard(item.text)
                                        toast = "Açıklama kopyalandı"
                                    } label: {
                                        Label("Açıklamayı kopyala", systemImage: "doc.on.doc")
                                    }
                                    Button {
                                        copyToClipboard(item.tweetURL)
                                        toast = "Link kopyalandı"
                                    } label: {
                                        Label("Linki kopyala", systemImage: "link")
                                    }
                                    if let url = URL(string: item.tweetURL) {
                                        Button {
                                            UIApplication.shared.open(url)
                                        } label: {
                                            Label("Tweeti aç", systemImage: "arrow.up.right.square")
                                        }
                                    }
                                }
                        }
                    }
                    .listStyle(.plain)
                    .scrollContentBackground(.hidden)
                }
            }
            .background(AppBackground())
            .navigationTitle("Geçmiş")
            .toolbar {
                if !store.items.isEmpty {
                    ToolbarItem(placement: .navigationBarTrailing) {
                        ShareLink(item: exportText) {
                            Image(systemName: "square.and.arrow.up")
                        }
                    }
                }
            }
            .toast($toast)
        }
    }
}

struct HistoryRow: View {
    let item: ReportItem

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack {
                Label(item.category.rawValue, systemImage: item.category.icon)
                    .font(.footnote.weight(.semibold))
                    .foregroundStyle(Color.indigo)
                Spacer()
                Text(item.done ? "Raporlandı" : "Bekliyor")
                    .font(.caption.weight(.semibold))
                    .padding(.horizontal, 8)
                    .padding(.vertical, 3)
                    .background((item.done ? Color.green : Color.orange).opacity(0.18), in: Capsule())
                    .foregroundStyle(item.done ? Color.green : Color.orange)
            }
            Text(item.text.isEmpty ? "(açıklama yok)" : item.text)
                .font(.subheadline)
                .lineLimit(4)
            Text(item.tweetURL)
                .font(.caption)
                .foregroundStyle(.secondary)
                .lineLimit(1)
            Text(item.date.formatted(date: .abbreviated, time: .shortened))
                .font(.caption2)
                .foregroundStyle(.tertiary)
        }
        .padding(14)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 16, style: .continuous))
    }
}

// MARK: - 4) Ayarlar

struct SettingsView: View {
    @EnvironmentObject private var store: HistoryStore
    @AppStorage("lang") private var langRaw = ReportLanguage.tr.rawValue
    @AppStorage("scanCount") private var scanCount = 20
    @State private var confirmClear = false

    private var version: String {
        let v = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "1.0"
        let b = Bundle.main.infoDictionary?["CFBundleVersion"] as? String ?? "1"
        return "\(v) (\(b))"
    }

    var body: some View {
        NavigationStack {
            Form {
                Section("Rapor dili") {
                    Picker("Açıklama dili", selection: $langRaw) {
                        ForEach(ReportLanguage.allCases) { l in
                            Text(l.label).tag(l.rawValue)
                        }
                    }
                    .pickerStyle(.segmented)
                }

                Section("Varsayılan tarama") {
                    Picker("Tweet sayısı", selection: $scanCount) {
                        ForEach([10, 20, 50, 100], id: \.self) { n in
                            Text("\(n)").tag(n)
                        }
                    }
                }

                Section("Raporlamadan önce") {
                    Label("Tweeti kendin açıp oku", systemImage: "eye")
                    Label("Alıntı ve linkin gerçek olduğunu doğrula", systemImage: "checkmark.shield")
                    Label("Yalnızca gerçekten kurallara aykırı içeriği raporla", systemImage: "hand.raised")
                    Label("Açıklamayı kısa ve olgusal tut", systemImage: "text.alignleft")
                }

                Section("Veri") {
                    Button("Geçmişi sil", role: .destructive) {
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
                    Text("Veriler yalnızca bu cihazda saklanır. Uygulama hiçbir sunucuya bağlanmaz; yalnızca Grok'u hazır prompt ile açar.")
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                }
            }
            .scrollContentBackground(.hidden)
            .background(AppBackground())
            .navigationTitle("Ayarlar")
            .alert("Tüm geçmiş silinsin mi?", isPresented: $confirmClear) {
                Button("Sil", role: .destructive) { store.clear() }
                Button("Vazgeç", role: .cancel) {}
            }
        }
    }
}