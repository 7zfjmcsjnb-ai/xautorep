import Foundation
import Security
import UIKit
import UserNotifications

// MARK: - Hata

struct AppError: LocalizedError {
    let message: String
    var errorDescription: String? { message }
}

// MARK: - Keychain (API anahtarları burada saklanır)

enum Keychain {
    private static let service = "ReportHelper"

    static func set(_ value: String, for account: String) {
        let base: [String: Any] = [
            kSecClass as String: kSecClassGenericPassword,
            kSecAttrService as String: service,
            kSecAttrAccount as String: account
        ]
        SecItemDelete(base as CFDictionary)
        guard !value.isEmpty else { return }
        var add = base
        add[kSecValueData as String] = Data(value.utf8)
        SecItemAdd(add as CFDictionary, nil)
    }

    static func get(_ account: String) -> String {
        let query: [String: Any] = [
            kSecClass as String: kSecClassGenericPassword,
            kSecAttrService as String: service,
            kSecAttrAccount as String: account,
            kSecReturnData as String: true,
            kSecMatchLimit as String: kSecMatchLimitOne
        ]
        var out: AnyObject?
        guard SecItemCopyMatching(query as CFDictionary, &out) == errSecSuccess,
              let data = out as? Data else { return "" }
        return String(data: data, encoding: .utf8) ?? ""
    }
}

// MARK: - Tercihler

enum Pref {
    static var useAPI: Bool {
        (UserDefaults.standard.string(forKey: "mode") ?? "api") == "api"
    }
    static var provider: AIProvider {
        AIProvider(rawValue: UserDefaults.standard.string(forKey: "provider") ?? "") ?? .openai
    }
    static var lang: ReportLanguage {
        ReportLanguage(rawValue: UserDefaults.standard.string(forKey: "lang") ?? "") ?? .tr
    }
}

// MARK: - Yapay zekâ sağlayıcıları

enum AIProvider: String, CaseIterable, Identifiable {
    case openai, anthropic, gemini, grok, openrouter, groq, mistral, cerebras, custom

    var id: String { rawValue }

    var name: String {
        switch self {
        case .openai: return "OpenAI (ChatGPT)"
        case .anthropic: return "Anthropic (Claude)"
        case .gemini: return "Google Gemini"
        case .grok: return "xAI Grok"
        case .openrouter: return "OpenRouter"
        case .groq: return "Groq (ücretsiz kota)"
        case .mistral: return "Mistral"
        case .cerebras: return "Cerebras (ücretsiz kota)"
        case .custom: return "Özel (OpenAI uyumlu)"
        }
    }

    var shortName: String {
        switch self {
        case .openai: return "ChatGPT"
        case .anthropic: return "Claude"
        case .gemini: return "Gemini"
        case .grok: return "Grok"
        case .openrouter: return "OpenRouter"
        case .groq: return "Groq"
        case .mistral: return "Mistral"
        case .cerebras: return "Cerebras"
        case .custom: return "Özel"
        }
    }

    var defaultModel: String {
        switch self {
        case .openai: return "gpt-4o-mini"
        case .anthropic: return "claude-haiku-5-5"
        case .gemini: return "gemini-3.8-flash"
        case .grok: return "grok-4"
        case .openrouter: return "openai/gpt-4o-mini"
        case .groq: return "llama-3.3-70b-versatile"
        case .mistral: return "mistral-small-latest"
        case .cerebras: return "llama-3.3-70b"
        case .custom: return ""
        }
    }

    var defaultBase: String {
        switch self {
        case .openai: return "https://api.openai.com/v1"
        case .grok: return "https://api.x.ai/v1"
        case .openrouter: return "https://openrouter.ai/api/v1"
        case .groq: return "https://api.groq.com/openai/v1"
        case .mistral: return "https://api.mistral.ai/v1"
        case .cerebras: return "https://api.cerebras.ai/v1"
        default: return ""
        }
    }

    /// Ücretsiz kullanım ipucu (kotalar zamanla değişebilir).
    var freeNote: String {
        switch self {
        case .gemini: return "Google AI Studio'dan ücretsiz API anahtarı alınabilir (günlük kota sınırlı)."
        case .groq: return "console.groq.com üzerinden ücretsiz anahtar alınabilir (kota sınırlı)."
        case .cerebras: return "cloud.cerebras.ai üzerinden ücretsiz anahtar alınabilir (kota sınırlı)."
        case .mistral: return "console.mistral.ai üzerinde ücretsiz deneme planı olabilir."
        case .openrouter: return "Model adı \":free\" ile biten modeller ücretsizdir (ör. bir ...:free modeli)."
        default: return ""
        }
    }

    var isOpenAICompatible: Bool { self != .anthropic && self != .gemini }

    var keyAccount: String { "key." + rawValue }
    var modelKey: String { "model." + rawValue }
    var baseKey: String { "base." + rawValue }

    var apiKey: String { Keychain.get(keyAccount) }

    var model: String {
        let m = UserDefaults.standard.string(forKey: modelKey) ?? ""
        return m.trimmed.isEmpty ? defaultModel : m.trimmed
    }

    var baseURL: String {
        let b = UserDefaults.standard.string(forKey: baseKey) ?? ""
        return b.trimmed.isEmpty ? defaultBase : b.trimmed
    }

    /// Tarayıcıda açılacak sohbet adresi. Prompt kısaysa hazır metinle açılır.
    func webURL(prompt: String) -> URL? {
        let enc = prompt.addingPercentEncoding(withAllowedCharacters: .alphanumerics) ?? ""
        let short = prompt.count <= 1800
        switch self {
        case .openai:
            return URL(string: short ? "https://chatgpt.com/?q=" + enc : "https://chatgpt.com/")
        case .anthropic:
            return URL(string: short ? "https://claude.ai/new?q=" + enc : "https://claude.ai/new")
        case .gemini:
            return URL(string: "https://gemini.google.com/app")
        case .grok:
            return URL(string: short ? "https://x.com/i/grok?text=" + enc : "https://x.com/i/grok")
        case .openrouter:
            return URL(string: "https://openrouter.ai/chat")
        case .groq, .mistral, .cerebras, .custom:
            return nil
        }
    }
}

enum Redirect {
    /// Prompt'u panoya kopyalar ve sağlayıcının sohbet sayfasını açar.
    @discardableResult
    static func open(provider: AIProvider, prompt: String) -> Bool {
        UIPasteboard.general.string = prompt
        Haptics.success()
        if let url = provider.webURL(prompt: prompt) {
            UIApplication.shared.open(url)
            return true
        }
        return false
    }
}

// MARK: - HTTP

enum HTTP {
    static func json(_ request: URLRequest) async throws -> [String: Any] {
        let result: (Data, URLResponse)
        do {
            result = try await URLSession.shared.data(for: request)
        } catch {
            throw AppError(message: "Bağlantı hatası: \(error.localizedDescription)")
        }
        let code = (result.1 as? HTTPURLResponse)?.statusCode ?? 0
        let obj = (try? JSONSerialization.jsonObject(with: result.0)) as? [String: Any] ?? [:]
        if !(200..<300).contains(code) {
            var detail = ""
            if let e = obj["error"] as? [String: Any], let m = e["message"] as? String {
                detail = m
            } else if let e = obj["error"] as? String {
                detail = e
            } else if let d = obj["detail"] as? String {
                detail = d
            } else if let t = obj["title"] as? String {
                detail = t
            }
            if code == 429 { detail = "İstek limiti aşıldı. " + detail }
            if code == 401 || code == 403 { detail = "Yetki hatası (anahtar veya izin). " + detail }
            throw AppError(message: "HTTP \(code) \(detail)")
        }
        return obj
    }
}

// MARK: - Yapay zekâ istemcisi

enum AIClient {
    static func complete(provider: AIProvider, system: String, user: String) async throws -> String {
        switch provider {
        case .anthropic: return try await anthropic(provider: provider, system: system, user: user)
        case .gemini: return try await gemini(provider: provider, system: system, user: user)
        default: return try await openAICompatible(provider: provider, system: system, user: user)
        }
    }

    /// Önce seçilen sağlayıcıyı dener (429'da bekleyip tekrar dener); olmazsa
    /// anahtarı girilmiş diğer sağlayıcılara geçer (Ayarlar'daki yedek seçeneği açıksa).
    static func completeSmart(primary: AIProvider, system: String, user: String) async throws -> String {
        do {
            return try await withRetry(provider: primary, system: system, user: user)
        } catch {
            let allowed = UserDefaults.standard.object(forKey: "fallback") as? Bool ?? true
            if !allowed || Task.isCancelled { throw error }
            for p in AIProvider.allCases where p != primary && !p.apiKey.isEmpty {
                if let r = try? await withRetry(provider: p, system: system, user: user) {
                    return r
                }
            }
            throw error
        }
    }

    private static func withRetry(provider: AIProvider, system: String, user: String) async throws -> String {
        var attempt = 0
        while true {
            do {
                return try await complete(provider: provider, system: system, user: user)
            } catch let e as AppError {
                if e.message.contains("HTTP 429") && attempt < 2 && !Task.isCancelled {
                    attempt += 1
                    try await Task.sleep(nanoseconds: UInt64(attempt) * 5_000_000_000)
                    continue
                }
                throw e
            }
        }
    }

    private static func requireKey(_ provider: AIProvider) throws -> String {
        let key = provider.apiKey
        if key.isEmpty {
            throw AppError(message: "\(provider.name) için API anahtarı girilmemiş (Ayarlar).")
        }
        return key
    }

    private static func requireModel(_ provider: AIProvider) throws -> String {
        let m = provider.model
        if m.isEmpty {
            throw AppError(message: "\(provider.name) için model adı girilmemiş (Ayarlar).")
        }
        return m
    }

    private static func openAICompatible(provider: AIProvider, system: String, user: String) async throws -> String {
        let key = try requireKey(provider)
        let model = try requireModel(provider)
        var base = provider.baseURL
        if base.isEmpty {
            throw AppError(message: "Adres (Base URL) girilmemiş (Ayarlar).")
        }
        while base.hasSuffix("/") { base.removeLast() }
        guard let url = URL(string: base + "/chat/completions") else {
            throw AppError(message: "Geçersiz adres: \(base)")
        }
        var messages: [[String: String]] = []
        if !system.isEmpty { messages.append(["role": "system", "content": system]) }
        messages.append(["role": "user", "content": user])
        let body: [String: Any] = ["model": model, "messages": messages]

        var req = URLRequest(url: url)
        req.httpMethod = "POST"
        req.timeoutInterval = 180
        req.setValue("Bearer \(key)", forHTTPHeaderField: "Authorization")
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        req.httpBody = try JSONSerialization.data(withJSONObject: body)

        let json = try await HTTP.json(req)
        guard let choices = json["choices"] as? [[String: Any]],
              let message = choices.first?["message"] as? [String: Any],
              let text = message["content"] as? String else {
            throw AppError(message: "Beklenmeyen yanıt biçimi.")
        }
        return text
    }

    private static func anthropic(provider: AIProvider, system: String, user: String) async throws -> String {
        let key = try requireKey(provider)
        let model = try requireModel(provider)
        var body: [String: Any] = [
            "model": model,
            "max_tokens": 4096,
            "messages": [["role": "user", "content": user]]
        ]
        if !system.isEmpty { body["system"] = system }

        var req = URLRequest(url: URL(string: "https://api.anthropic.com/v1/messages")!)
        req.httpMethod = "POST"
        req.timeoutInterval = 180
        req.setValue(key, forHTTPHeaderField: "x-api-key")
        req.setValue("2023-06-01", forHTTPHeaderField: "anthropic-version")
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        req.httpBody = try JSONSerialization.data(withJSONObject: body)

        let json = try await HTTP.json(req)
        guard let blocks = json["content"] as? [[String: Any]] else {
            throw AppError(message: "Beklenmeyen yanıt biçimi.")
        }
        var text = ""
        for block in blocks {
            if (block["type"] as? String) == "text", let t = block["text"] as? String {
                text += t
            }
        }
        if text.isEmpty { throw AppError(message: "Yanıt boş geldi.") }
        return text
    }

    private static func gemini(provider: AIProvider, system: String, user: String) async throws -> String {
        let key = try requireKey(provider)
        let model = try requireModel(provider)
        guard let url = URL(string: "https://generativelanguage.googleapis.com/v1beta/models/\(model):generateContent") else {
            throw AppError(message: "Geçersiz model adı.")
        }
        var body: [String: Any] = [
            "contents": [["role": "user", "parts": [["text": user]]]]
        ]
        if !system.isEmpty {
            body["systemInstruction"] = ["parts": [["text": system]]]
        }

        var req = URLRequest(url: url)
        req.httpMethod = "POST"
        req.timeoutInterval = 180
        req.setValue(key, forHTTPHeaderField: "x-goog-api-key")
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        req.httpBody = try JSONSerialization.data(withJSONObject: body)

        let json = try await HTTP.json(req)
        guard let candidates = json["candidates"] as? [[String: Any]],
              let content = candidates.first?["content"] as? [String: Any],
              let parts = content["parts"] as? [[String: Any]] else {
            throw AppError(message: "Yanıt alınamadı (içerik filtrelenmiş olabilir).")
        }
        var text = ""
        for part in parts {
            if let t = part["text"] as? String { text += t }
        }
        if text.isEmpty { throw AppError(message: "Yanıt boş geldi.") }
        return text
    }
}

// MARK: - X (Twitter) istemcisi

struct TimelineResult {
    var tweets: [TweetRecord]
    var note: String?
}

enum XClient {
    static var token: String { Keychain.get("key.xapi") }

    private static func get(_ path: String, query: [URLQueryItem]) async throws -> [String: Any] {
        guard var comps = URLComponents(string: "https://api.x.com" + path) else {
            throw AppError(message: "Geçersiz adres.")
        }
        if !query.isEmpty { comps.queryItems = query }
        guard let url = comps.url else { throw AppError(message: "Geçersiz adres.") }
        var req = URLRequest(url: url)
        req.timeoutInterval = 60
        req.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")
        return try await HTTP.json(req)
    }

    private static func fullText(_ d: [String: Any]) -> String {
        if let n = d["note_tweet"] as? [String: Any], let t = n["text"] as? String, !t.isEmpty {
            return t
        }
        return d["text"] as? String ?? ""
    }

    static func testToken() async throws -> String {
        let j = try await get("/2/users/by/username/x", query: [])
        let d = j["data"] as? [String: Any]
        return (d?["name"] as? String) ?? "tamam"
    }

    /// Tek tweet: token varsa X API, yoksa (veya başarısızsa) herkese açık oEmbed.
    static func fetchTweet(url: String) async throws -> TweetRecord {
        guard let id = tweetID(from: url) else {
            throw AppError(message: "Linkten tweet ID'si okunamadı.")
        }
        let nameFromURL = tweetUsername(from: url) ?? "i"

        if !token.isEmpty {
            do {
                let j = try await get("/2/tweets/\(id)", query: [
                    URLQueryItem(name: "tweet.fields", value: "created_at,public_metrics,note_tweet"),
                    URLQueryItem(name: "expansions", value: "author_id"),
                    URLQueryItem(name: "user.fields", value: "username")
                ])
                if let d = j["data"] as? [String: Any] {
                    var uname = nameFromURL
                    if let inc = j["includes"] as? [String: Any],
                       let users = inc["users"] as? [[String: Any]],
                       let n = users.first?["username"] as? String {
                        uname = n
                    }
                    let m = d["public_metrics"] as? [String: Any]
                    return TweetRecord(
                        id: id,
                        text: fullText(d),
                        createdAt: d["created_at"] as? String ?? "",
                        username: uname,
                        likes: m?["like_count"] as? Int ?? 0,
                        retweets: m?["retweet_count"] as? Int ?? 0,
                        replies: m?["reply_count"] as? Int ?? 0
                    )
                }
            } catch {
                // API başarısız olursa oEmbed'e düşülür.
            }
        }
        return try await oembed(url: url, id: id, fallbackUser: nameFromURL)
    }

    private static func oembed(url: String, id: String, fallbackUser: String) async throws -> TweetRecord {
        let target = url
            .replacingOccurrences(of: "://www.x.com", with: "://twitter.com")
            .replacingOccurrences(of: "://x.com", with: "://twitter.com")
        var comps = URLComponents(string: "https://publish.twitter.com/oembed")!
        comps.queryItems = [
            URLQueryItem(name: "url", value: target),
            URLQueryItem(name: "omit_script", value: "true"),
            URLQueryItem(name: "dnt", value: "true")
        ]
        guard let reqURL = comps.url else { throw AppError(message: "Geçersiz adres.") }
        let j: [String: Any]
        do {
            j = try await HTTP.json(URLRequest(url: reqURL))
        } catch {
            throw AppError(message: "Tweet okunamadı (silinmiş, korumalı veya erişilemez olabilir). \(error.localizedDescription)")
        }
        guard let html = j["html"] as? String else {
            throw AppError(message: "Tweet içeriği okunamadı.")
        }
        let user = (j["author_url"] as? String).flatMap { URL(string: $0)?.lastPathComponent } ?? fallbackUser
        return TweetRecord(id: id, text: plainText(fromEmbed: html), createdAt: "", username: user)
    }

    static func plainText(fromEmbed html: String) -> String {
        guard let r = html.range(of: "(?s)<p[^>]*>.*?</p>", options: .regularExpression) else { return "" }
        var s = String(html[r])
        s = s.replacingOccurrences(of: "^<p[^>]*>", with: "", options: .regularExpression)
        s = s.replacingOccurrences(of: "</p>$", with: "", options: .regularExpression)
        s = s.replacingOccurrences(of: "<br\\s*/?>", with: "\n", options: .regularExpression)
        s = s.replacingOccurrences(of: "<[^>]+>", with: "", options: .regularExpression)
        s = s.replacingOccurrences(of: "&lt;", with: "<")
        s = s.replacingOccurrences(of: "&gt;", with: ">")
        s = s.replacingOccurrences(of: "&quot;", with: "\"")
        s = s.replacingOccurrences(of: "&#39;", with: "'")
        s = s.replacingOccurrences(of: "&#x27;", with: "'")
        s = s.replacingOccurrences(of: "&nbsp;", with: " ")
        s = s.replacingOccurrences(of: "&amp;", with: "&")
        return s.trimmed
    }

    /// Bir hesabın tweetlerini X API ile sayfa sayfa çeker.
    @MainActor
    static func fetchTimeline(
        username: String,
        limit: Int,
        includeReplies: Bool,
        includeRetweets: Bool,
        progress: (String) -> Void
    ) async throws -> TimelineResult {
        if token.isEmpty {
            throw AppError(message: "X API Bearer token girilmemiş. Ayarlar → X API bölümünden ekle.")
        }
        let u = try await get("/2/users/by/username/\(username)", query: [])
        guard let ud = u["data"] as? [String: Any], let uid = ud["id"] as? String else {
            throw AppError(message: "Kullanıcı bulunamadı: @\(username)")
        }
        let uname = (ud["username"] as? String) ?? username

        var excludes: [String] = []
        if !includeReplies { excludes.append("replies") }
        if !includeRetweets { excludes.append("retweets") }

        var out: [TweetRecord] = []
        var next: String? = nil
        var note: String? = nil

        while out.count < limit {
            var q = [
                URLQueryItem(name: "max_results", value: String(min(100, max(5, limit - out.count)))),
                URLQueryItem(name: "tweet.fields", value: "created_at,public_metrics,note_tweet")
            ]
            if !excludes.isEmpty {
                q.append(URLQueryItem(name: "exclude", value: excludes.joined(separator: ",")))
            }
            if let n = next {
                q.append(URLQueryItem(name: "pagination_token", value: n))
            }
            do {
                let j = try await get("/2/users/\(uid)/tweets", query: q)
                let arr = j["data"] as? [[String: Any]] ?? []
                for d in arr {
                    guard let id = d["id"] as? String else { continue }
                    let m = d["public_metrics"] as? [String: Any]
                    out.append(TweetRecord(
                        id: id,
                        text: fullText(d),
                        createdAt: d["created_at"] as? String ?? "",
                        username: uname,
                        likes: m?["like_count"] as? Int ?? 0,
                        retweets: m?["retweet_count"] as? Int ?? 0,
                        replies: m?["reply_count"] as? Int ?? 0
                    ))
                }
                progress("\(out.count) tweet çekildi…")
                next = (j["meta"] as? [String: Any])?["next_token"] as? String
                if next == nil || arr.isEmpty { break }
            } catch {
                if out.isEmpty { throw error }
                note = "Yarıda kesildi: \(error.localizedDescription)"
                break
            }
        }
        return TimelineResult(tweets: Array(out.prefix(limit)), note: note)
    }
}

// MARK: - Prompt'lar

enum PromptBuilder {
    static let system = """
    Sen X (Twitter) kurallarını ve topluluk standartlarını bilen titiz bir içerik moderasyonu asistanısın. \
    Yalnızca AÇIKÇA kural ihlali olan içerikleri işaretlersin; şüpheli olanları, sert ama ihlal olmayan eleştiriyi, \
    ironiyi ve haberleri işaretlemezsin. Verilmeyen içeriği uydurmaz, alıntıyı değiştirmezsin. \
    Yalnızca istenen JSON biçiminde yanıt verirsin.
    """

    static func analysis(tweets: [TweetRecord], topics: Set<ScanTopic>, lang: ReportLanguage, hint: String = "") -> String {
        let topicList = ScanTopic.allCases
            .filter { topics.contains($0) }
            .map { $0.rawValue.lowercased() }
            .joined(separator: ", ")
        let list = tweets.map { t -> String in
            let flat = t.text.replacingOccurrences(of: "\n", with: " ").shortened(to: 600)
            return "ID: \(t.id)\nMETİN: \(flat)"
        }.joined(separator: "\n---\n")
        return """
        Aşağıdaki tweetleri incele. Yalnızca şu türlerde AÇIK ihlal içerenleri bul: \(topicList).
        Çıktı: SADECE bir JSON dizisi ver, başka metin yazma. Her öğe şu biçimde olsun: \
        {"id": "<tweet ID, string>", "category": "<Nefret dolu davranış | Taciz | Şiddet içeren konuşma | Spam | Diğer>", \
        "reason": "<tek cümle gerekçe>", \
        "description": "<X rapor formuna yazılacak, en fazla 250 karakterlik, olgusal \(lang.promptName) açıklama>"}
        Hiç ihlal yoksa [] döndür. Listede olmayan ID kullanma.\(hint)

        TWEETLER:
        \(list)
        """
    }

    static func verdict(url: String, text: String, category: ReportCategory?, lang: ReportLanguage, hint: String = "") -> String {
        var catLine = ""
        if let c = category {
            catLine = "Kullanıcının seçtiği kategori: \(c.rawValue). Uymuyorsa kendi önerini yaz.\n"
        }
        return """
        Aşağıdaki tweeti X kurallarına göre değerlendir.
        Tweet linki: \(url)
        Tweet metni: \(text)
        \(catLine)Çıktı: SADECE bir JSON nesnesi ver, başka metin yazma: \
        {"violates": true veya false, "category": "<Nefret dolu davranış | Taciz | Şiddet içeren konuşma | Spam | Diğer>", \
        "reason": "<tek cümle gerekçe>", \
        "description": "<en fazla 250 karakterlik, olgusal \(lang.promptName) rapor açıklaması; ihlal yoksa boş bırak>"}\(hint)
        """
    }
}

// MARK: - Yanıt ayrıştırma

enum Parser {
    struct Verdict {
        var violates: Bool
        var category: ReportCategory
        var reason: String
        var description: String
    }

    static func jsonData(in text: String, open: Character, close: Character) -> Data? {
        guard let s = text.firstIndex(of: open),
              let e = text.lastIndex(of: close),
              s < e else { return nil }
        return String(text[s...e]).data(using: .utf8)
    }

    /// Yanıtta geçerli bir JSON dizisi var mı? (Boş dizi de geçerlidir.)
    static func hasArray(_ text: String) -> Bool {
        guard let data = jsonData(in: text, open: "[", close: "]") else { return false }
        return (try? JSONSerialization.jsonObject(with: data)) is [Any]
    }

    /// Yalnızca elimizdeki tweetlerde gerçekten var olan ID'leri kabul eder (uydurmaya karşı).
    static func findings(from text: String, tweets: [TweetRecord]) -> [Finding] {
        guard let data = jsonData(in: text, open: "[", close: "]"),
              let arr = try? JSONSerialization.jsonObject(with: data) as? [[String: Any]] else { return [] }
        let map = Dictionary(tweets.map { ($0.id, $0) }, uniquingKeysWith: { a, _ in a })
        var out: [Finding] = []
        var seen = Set<String>()
        for d in arr {
            var id = ""
            if let s = d["id"] as? String {
                id = s
            } else if let n = d["id"] as? NSNumber {
                id = n.stringValue
            }
            guard let tweet = map[id], !seen.contains(id) else { continue }
            seen.insert(id)
            let category = ReportCategory.match((d["category"] as? String) ?? "")
            let reason = (d["reason"] as? String) ?? ""
            let desc = ((d["description"] as? String) ?? "").trimmed.shortened(to: 250)
            out.append(Finding(tweet: tweet, category: category, reason: reason, description: desc))
        }
        return out
    }

    static func verdict(from text: String) -> Verdict? {
        guard let data = jsonData(in: text, open: "{", close: "}"),
              let d = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else { return nil }
        var violates = false
        if let b = d["violates"] as? Bool {
            violates = b
        } else if let s = d["violates"] as? String {
            violates = s.lowercased() == "true"
        }
        return Verdict(
            violates: violates,
            category: ReportCategory.match((d["category"] as? String) ?? ""),
            reason: (d["reason"] as? String) ?? "",
            description: ((d["description"] as? String) ?? "").trimmed.shortened(to: 250)
        )
    }
}

// MARK: - Toplu analiz

@MainActor
enum Analyzer {
    static func analyze(
        tweets: [TweetRecord],
        topics: Set<ScanTopic>,
        lang: ReportLanguage,
        provider: AIProvider,
        hint: String = "",
        progress: (String) -> Void
    ) async throws -> [Finding] {
        let size = 25
        var batches: [[TweetRecord]] = []
        var i = 0
        while i < tweets.count {
            batches.append(Array(tweets[i..<min(i + size, tweets.count)]))
            i += size
        }
        var found: [Finding] = []
        var seen = Set<String>()
        for (n, batch) in batches.enumerated() {
            try Task.checkCancellation()
            progress("Analiz ediliyor \(n + 1)/\(batches.count)…")
            let reply = try await AIClient.completeSmart(
                primary: provider,
                system: PromptBuilder.system,
                user: PromptBuilder.analysis(tweets: batch, topics: topics, lang: lang, hint: hint)
            )
            for f in Parser.findings(from: reply, tweets: batch) where !seen.contains(f.id) {
                seen.insert(f.id)
                found.append(f)
            }
        }
        return found
    }
}

// MARK: - Arşiv (Belgeler klasörü / Dosyalar uygulaması)

enum Archive {
    static var directory: URL {
        let base = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask)[0]
        let dir = base.appendingPathComponent("Arsiv", isDirectory: true)
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        return dir
    }

    private static func stamp() -> String {
        let f = DateFormatter()
        f.locale = Locale(identifier: "en_US_POSIX")
        f.dateFormat = "yyyyMMdd_HHmmss"
        return f.string(from: Date())
    }

    /// JSON + CSV + TXT olarak kaydeder, JSON dosyasının adresini döndürür.
    @discardableResult
    static func save(username: String, tweets: [TweetRecord]) -> URL? {
        let base = "\(username)_\(stamp())"
        let dir = directory
        var jsonURL: URL? = nil

        let enc = JSONEncoder()
        enc.outputFormatting = [.prettyPrinted, .sortedKeys]
        if let data = try? enc.encode(tweets) {
            let u = dir.appendingPathComponent(base + ".json")
            if (try? data.write(to: u)) != nil { jsonURL = u }
        }
        try? csv(tweets).write(to: dir.appendingPathComponent(base + ".csv"), atomically: true, encoding: .utf8)
        try? txt(tweets).write(to: dir.appendingPathComponent(base + ".txt"), atomically: true, encoding: .utf8)
        return jsonURL
    }

    static func files() -> [URL] {
        let urls = (try? FileManager.default.contentsOfDirectory(
            at: directory,
            includingPropertiesForKeys: [.contentModificationDateKey, .fileSizeKey],
            options: [.skipsHiddenFiles]
        )) ?? []
        return urls.sorted { a, b in
            let da = (try? a.resourceValues(forKeys: [.contentModificationDateKey]))?.contentModificationDate ?? Date.distantPast
            let db = (try? b.resourceValues(forKeys: [.contentModificationDateKey]))?.contentModificationDate ?? Date.distantPast
            return da > db
        }
    }

    static func load(_ url: URL) -> [TweetRecord]? {
        guard let data = try? Data(contentsOf: url) else { return nil }
        return try? JSONDecoder().decode([TweetRecord].self, from: data)
    }

    static func delete(_ url: URL) {
        try? FileManager.default.removeItem(at: url)
    }

    static func csv(_ tweets: [TweetRecord]) -> String {
        func esc(_ s: String) -> String {
            "\"" + s.replacingOccurrences(of: "\"", with: "\"\"") + "\""
        }
        var lines = ["id,date,username,text,likes,retweets,replies,url"]
        for t in tweets {
            let cols = [t.id, t.createdAt, t.username, esc(t.text), String(t.likes), String(t.retweets), String(t.replies), t.url]
            lines.append(cols.joined(separator: ","))
        }
        return lines.joined(separator: "\n")
    }

    static func txt(_ tweets: [TweetRecord]) -> String {
        tweets.map { "[\($0.createdAt)] \($0.url)\n\($0.text)" }.joined(separator: "\n\n----------\n\n")
    }
}

// MARK: - Sonuç hatırlatıcısı (yerel bildirim, ücretsiz)

enum Reminders {
    static var enabled: Bool {
        UserDefaults.standard.object(forKey: "remind") as? Bool ?? true
    }

    /// Rapor gönderildikten 48 saat sonra "sonucu gir" hatırlatması planlar.
    static func schedule(id: UUID) {
        guard enabled else { return }
        let center = UNUserNotificationCenter.current()
        center.requestAuthorization(options: [.alert, .sound]) { granted, _ in
            guard granted else { return }
            let content = UNMutableNotificationContent()
            content.title = "Rapor sonucu"
            content.body = "X raporunu yanıtladı mı? Sonucu gir, Rapor Zekâsı öğrensin."
            content.sound = .default
            let trigger = UNTimeIntervalNotificationTrigger(timeInterval: 60 * 60 * 48, repeats: false)
            center.add(UNNotificationRequest(identifier: id.uuidString, content: content, trigger: trigger))
        }
    }

    static func cancel(id: UUID) {
        UNUserNotificationCenter.current().removePendingNotificationRequests(withIdentifiers: [id.uuidString])
    }
}
