import Foundation

// MARK: - Naive Bayes modeli (tamamen cihazda)

struct NBModel {
    var accepted = 0
    var rejected = 0
    var wa: [String: Int] = [:]
    var wr: [String: Int] = [:]
    var totalA = 0
    var totalR = 0

    /// sign = -1 ile bir örneği modelden geri çıkarır (çapraz doğrulama için).
    mutating func add(_ toks: [String], accepted isAccepted: Bool, sign: Int = 1) {
        if isAccepted {
            accepted += sign
        } else {
            rejected += sign
        }
        for t in toks {
            if isAccepted {
                wa[t, default: 0] += sign
                totalA += sign
            } else {
                wr[t, default: 0] += sign
                totalR += sign
            }
        }
    }

    func logOdds(_ toks: [String]) -> Double {
        let v = Double(max(wa.count + wr.count, 1))
        var sum = 0.0
        var n = 0
        for t in toks {
            let a = wa[t] ?? 0
            let r = wr[t] ?? 0
            if a <= 0 && r <= 0 { continue }
            let pa = (Double(max(a, 0)) + 1) / (Double(max(totalA, 0)) + v)
            let pr = (Double(max(r, 0)) + 1) / (Double(max(totalR, 0)) + v)
            sum += log(pa / pr)
            n += 1
        }
        let prior = log((Double(accepted) + 1) / (Double(rejected) + 1))
        let damped = n > 0 ? sum / max(1, Double(n).squareRoot()) : 0
        return prior + damped
    }
}

// MARK: - Rapor Zekâsı

/// Kullanıcının girdiği rapor sonuçlarından öğrenen küçük, cihaz içi model.
/// - Bir tweetin/raporun kabul edilme şansını tahmin eder.
/// - Daha önce kabul edilen açıklamalardan öneri üretir.
/// - Dış yapay zekâya gönderilen prompt'lara kendi başarılı örneklerini ekler.
final class LocalAI: ObservableObject {
    @Published private(set) var model = NBModel()
    @Published private(set) var labeled: [ReportItem] = []
    @Published private(set) var accuracy: Double? = nil

    var enabled: Bool {
        UserDefaults.standard.object(forKey: "localAI") as? Bool ?? true
    }

    var ready: Bool { model.accepted >= 2 && model.rejected >= 2 }

    // MARK: Öğrenme

    /// Modeli, sonucu girilmiş tüm kayıtlardan yeniden kurar (tekrar/çift sayım olmaz).
    func rebuild(items: [ReportItem]) {
        let l = items.filter { $0.outcome != nil }
        var m = NBModel()
        for it in l {
            m.add(Self.features(text: it.quote ?? it.text, category: it.category),
                  accepted: it.outcome == Outcome.accepted)
        }
        model = m
        labeled = l
        accuracy = Self.leaveOneOut(Array(l.prefix(400)), model: m)
    }

    private static func leaveOneOut(_ items: [ReportItem], model: NBModel) -> Double? {
        guard model.accepted >= 2, model.rejected >= 2, !items.isEmpty else { return nil }
        var m = model
        var correct = 0
        for it in items {
            let toks = features(text: it.quote ?? it.text, category: it.category)
            let acc = it.outcome == Outcome.accepted
            m.add(toks, accepted: acc, sign: -1)
            let p = sigmoid(m.logOdds(toks))
            if (p >= 0.5) == acc { correct += 1 }
            m.add(toks, accepted: acc, sign: 1)
        }
        return Double(correct) / Double(items.count)
    }

    // MARK: Tahmin

    /// Raporun kabul edilme olasılığı (0.05–0.95). Yeterli veri yoksa nil.
    func score(text: String, category: ReportCategory) -> Double? {
        guard enabled, ready else { return nil }
        let p = Self.sigmoid(model.logOdds(Self.features(text: text, category: category)))
        return min(max(p, 0.05), 0.95)
    }

    /// Mevcut tweete en çok benzeyen, daha önce KABUL EDİLMİŞ raporun açıklaması.
    func suggest(text: String, category: ReportCategory) -> String? {
        guard enabled else { return nil }
        let target = Set(Self.tokens(text))
        guard !target.isEmpty else { return nil }
        var bestScore = 0.0
        var bestText: String? = nil
        for it in labeled where it.outcome == Outcome.accepted && !it.text.isEmpty {
            let other = Set(Self.tokens(it.quote ?? it.text))
            let union = target.union(other).count
            if union == 0 { continue }
            var sim = Double(target.intersection(other).count) / Double(union)
            if it.category == category { sim += 0.1 }
            if sim > bestScore {
                bestScore = sim
                bestText = it.text
            }
        }
        return bestText
    }

    /// Dış yapay zekâya gönderilen prompt'a eklenen "öğrenme notu".
    func fewShotBlock(category: ReportCategory? = nil) -> String {
        guard enabled else { return "" }
        let acc = labeled
            .filter { $0.outcome == Outcome.accepted && !$0.text.isEmpty && (category == nil || $0.category == category) }
            .sorted { $0.date > $1.date }
            .prefix(3)
        let rej = labeled
            .filter { $0.outcome == Outcome.rejected && !$0.text.isEmpty }
            .sorted { $0.date > $1.date }
            .prefix(2)
        if acc.isEmpty && rej.isEmpty { return "" }
        var s = "\n\nÖĞRENME NOTU (bu kullanıcının geçmiş raporlarından):\n"
        if !acc.isEmpty {
            s += "X'in KABUL ETTİĞİ açıklama örnekleri (üslubu ve netliği referans al, kopyalama):\n"
            s += acc.map { "- " + $0.text.shortened(to: 250) }.joined(separator: "\n") + "\n"
        }
        if !rej.isEmpty {
            s += "X'in KABUL ETMEDİĞİ açıklamalar (bu tarz genel ve öznel yazımdan kaçın):\n"
            s += rej.map { "- " + $0.text.shortened(to: 250) }.joined(separator: "\n") + "\n"
        }
        return s
    }

    // MARK: Metin işleme

    private static func sigmoid(_ x: Double) -> Double {
        1 / (1 + exp(-x))
    }

    private static func features(text: String, category: ReportCategory) -> [String] {
        tokens(text) + ["cat_" + category.rawValue]
    }

    /// Küçük harfe çevirir, Türkçe harfleri sadeleştirir, kelimeleri 5 harfe kırpar
    /// (basit bir Türkçe kök bulma), tekli ve ikili kelime özellikleri üretir.
    static func tokens(_ text: String) -> [String] {
        var t = text.lowercased()
        t = t.replacingOccurrences(of: "\u{307}", with: "")
        t = t.replacingOccurrences(of: "https?://\\S+", with: " ", options: .regularExpression)
        t = t.replacingOccurrences(of: "@\\w+", with: " ", options: .regularExpression)
        let fold: [Character: Character] = ["ı": "i", "ş": "s", "ğ": "g", "ü": "u", "ö": "o", "ç": "c"]
        let folded = String(t.map { fold[$0] ?? $0 })
        let words = folded
            .split { !$0.isLetter && !$0.isNumber }
            .map { String($0) }
            .filter { $0.count >= 2 }
            .map { String($0.prefix(5)) }
        var out = words
        if words.count > 1 {
            for i in 0..<(words.count - 1) {
                out.append(words[i] + "_" + words[i + 1])
            }
        }
        return out
    }
}
