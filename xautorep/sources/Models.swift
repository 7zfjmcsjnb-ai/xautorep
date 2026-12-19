import Foundation

// MARK: - Temel modeller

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

    /// Yapay zekânın döndürdüğü serbest metni en yakın kategoriye çevirir.
    static func match(_ raw: String) -> ReportCategory {
        let l = raw.lowercased()
        if l.contains("nefret") || l.contains("hate") || l.contains("rkçı") || l.contains("racis") { return .hateful }
        if l.contains("taciz") || l.contains("harass") || l.contains("hakaret") || l.contains("abuse") || l.contains("küfür") { return .harassment }
        if l.contains("şiddet") || l.contains("violen") || l.contains("tehdit") || l.contains("threat") { return .violent }
        if l.contains("spam") { return .spam }
        return .other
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

/// Rapor sırasındaki kayıt (telefonda saklanır).
struct ReportItem: Identifiable, Codable, Equatable {
    var id = UUID()
    var tweetURL: String
    var category: ReportCategory
    var text: String
    var date = Date()
    var done = false
    var quote: String? = nil
    var outcome: String? = nil   // "accepted" (X kabul etti) / "rejected" (X reddetti)
}

enum Outcome {
    static let accepted = "accepted"
    static let rejected = "rejected"
}

/// Çekilmiş (veya arşivden yüklenmiş) tek bir tweet.
struct TweetRecord: Identifiable, Codable, Hashable {
    var id: String
    var text: String
    var createdAt: String
    var username: String
    var likes: Int = 0
    var retweets: Int = 0
    var replies: Int = 0

    var url: String { "https://x.com/\(username)/status/\(id)" }
}

/// Yapay zekânın "ihlal olabilir" dediği tweet.
struct Finding: Identifiable {
    let tweet: TweetRecord
    var category: ReportCategory
    var reason: String
    var description: String
    var selected = true

    var id: String { tweet.id }
}

/// Sekmeler arasında paylaşılan çalışma alanı.
final class Workspace: ObservableObject {
    @Published var selectedTab = 0
    @Published var username = ""
    @Published var tweets: [TweetRecord] = []
    @Published var findings: [Finding] = []
    /// Panodan / dosyadan gelen ve ilgili sekmenin işleyeceği bekleyen girdiler.
    @Published var pendingURL: String? = nil
    @Published var pendingLinks: String? = nil
}

// MARK: - Rapor sırası deposu (UserDefaults)

final class HistoryStore: ObservableObject {
    @Published var items: [ReportItem] = [] {
        didSet { save() }
    }

    private let key = "report_history_v2"

    init() {
        load()
    }

    @discardableResult
    func add(url: String, category: ReportCategory, text: String, quote: String? = nil) -> Bool {
        if items.contains(where: { $0.tweetURL == url }) { return false }
        items.insert(ReportItem(tweetURL: url, category: category, text: text, quote: quote), at: 0)
        return true
    }

    func update(_ id: UUID, text: String) {
        guard let i = items.firstIndex(where: { $0.id == id }) else { return }
        if items[i].text != text { items[i].text = text }
    }

    func toggle(_ id: UUID) {
        guard let i = items.firstIndex(where: { $0.id == id }) else { return }
        items[i].done.toggle()
        if items[i].done {
            Reminders.schedule(id: id)
        } else {
            Reminders.cancel(id: id)
        }
    }

    func markDone(_ id: UUID) {
        guard let i = items.firstIndex(where: { $0.id == id }) else { return }
        let wasDone = items[i].done
        items[i].done = true
        if !wasDone { Reminders.schedule(id: id) }
    }

    /// Raporun sonucunu kaydeder (nil = temizle). Sonuç girilen rapor "raporlandı" sayılır.
    func setOutcome(_ id: UUID, _ outcome: String?) {
        guard let i = items.firstIndex(where: { $0.id == id }) else { return }
        items[i].outcome = outcome
        if outcome != nil {
            items[i].done = true
            Reminders.cancel(id: id)
        }
    }

    func clearOutcomes() {
        for i in items.indices { items[i].outcome = nil }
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

// MARK: - Yardımcı fonksiyonlar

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

    var trimmed: String { trimmingCharacters(in: .whitespacesAndNewlines) }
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

func tweetID(from url: String) -> String? {
    guard let r = url.range(of: "/status/") else { return nil }
    let digits = url[r.upperBound...].prefix { $0.isASCII && $0.isNumber }
    return digits.isEmpty ? nil : String(digits)
}

func tweetUsername(from url: String) -> String? {
    guard let u = URL(string: url) else { return nil }
    let parts = u.pathComponents.filter { $0 != "/" }
    return parts.first
}
