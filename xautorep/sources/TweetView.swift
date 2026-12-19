import SwiftUI
import UIKit

struct TweetView: View {
    @EnvironmentObject private var store: HistoryStore
    @EnvironmentObject private var ai: LocalAI
    @EnvironmentObject private var workspace: Workspace

    @AppStorage("localAI") private var localAI = true
    @AppStorage("lang") private var langRaw = ReportLanguage.tr.rawValue
    @AppStorage("mode") private var mode = "api"
    @AppStorage("provider") private var providerRaw = AIProvider.openai.rawValue

    @State private var urlText = ""
    @State private var tweetText = ""
    @State private var category: ReportCategory = .harassment
    @State private var description = ""
    @State private var reason = ""
    @State private var verdict: Parser.Verdict?
    @State private var busy = false
    @State private var status = ""
    @State private var job: Task<Void, Never>?
    @State private var toast: String?
    @State private var errorText: String?

    private let limit = 250

    private var provider: AIProvider { AIProvider(rawValue: providerRaw) ?? .openai }
    private var lang: ReportLanguage { ReportLanguage(rawValue: langRaw) ?? .tr }
    private var useAPI: Bool { mode == "api" }
    private var cleanURL: String? { cleanTweetURL(urlText) }
    private var hasInput: Bool { !urlText.trimmed.isEmpty }

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(spacing: 16) {
                    HeroHeader(
                        icon: "link",
                        title: "Tweet raporu",
                        subtitle: "İçeriği çek, değerlendir, açıklamayı hazırla"
                    )

                    linkCard
                    tweetCard

                    if busy {
                        BusyBanner(text: status) { job?.cancel() }
                    }

                    aiButtons

                    if let v = verdict {
                        verdictCard(v)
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

                    descriptionCard
                }
                .padding(16)
            }
            .scrollDismissesKeyboard(.interactively)
            .background(AppBackground())
            .navigationTitle("Tweet")
            .toast($toast)
            .errorAlert($errorText)
            .onAppear { consumePending() }
            .onChange(of: workspace.pendingURL) { _ in consumePending() }
        }
    }

    // MARK: Kartlar

    private var linkCard: some View {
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
    }

    private var tweetCard: some View {
        Card("Tweet metni", icon: "quote.bubble") {
            TextEditor(text: $tweetText)
                .scrollContentBackground(.hidden)
                .frame(minHeight: 110)
                .inputBox()
            Text("Otomatik çekilir. Çekilemezse metni elle yapıştırabilirsin.")
                .font(.footnote)
                .foregroundStyle(.secondary)
            HStack(spacing: 8) {
                Button {
                    run { try await fetchTweet() }
                } label: {
                    Label("Tweeti çek", systemImage: "arrow.down.circle")
                }
                .buttonStyle(SecondaryButtonStyle())
                .disabled(busy || cleanURL == nil)

                Button {
                    tweetText = UIPasteboard.general.string ?? ""
                } label: {
                    Label("Yapıştır", systemImage: "doc.on.clipboard")
                }
                .buttonStyle(SecondaryButtonStyle())
            }
        }
    }

    @ViewBuilder
    private var aiButtons: some View {
        VStack(spacing: 10) {
            if useAPI {
                Button {
                    run {
                        if tweetText.trimmed.isEmpty { try await fetchTweet() }
                        try await evaluate()
                    }
                } label: {
                    Label("Çek ve \(provider.shortName) ile değerlendir", systemImage: "wand.and.stars")
                }
                .buttonStyle(PrimaryButtonStyle())
                .disabled(busy || cleanURL == nil)
            } else {
                Button {
                    run {
                        if tweetText.trimmed.isEmpty { try await fetchTweet() }
                        sendWeb()
                    }
                } label: {
                    Label("Çek ve \(provider.shortName)'a gönder", systemImage: "wand.and.stars")
                }
                .buttonStyle(PrimaryButtonStyle())
                .disabled(busy || cleanURL == nil)

                Button {
                    pasteReply()
                } label: {
                    Label("Cevabı yapıştır ve ayrıştır", systemImage: "doc.on.clipboard")
                }
                .buttonStyle(SecondaryButtonStyle())
            }
        }
    }

    private func verdictCard(_ v: Parser.Verdict) -> some View {
        Card(v.violates ? "Olası ihlal" : "İhlal bulunmadı", icon: v.violates ? "exclamationmark.triangle.fill" : "checkmark.shield.fill") {
            if !v.reason.isEmpty {
                Text(v.reason).font(.subheadline)
            }
            if !v.violates {
                Text("Yapay zekâ bu tweetin kural ihlali olmadığını düşünüyor. Yine de kendin kontrol et; ihlal yoksa raporlama.")
                    .font(.footnote)
                    .foregroundStyle(.secondary)
            }
        }
    }

    private var descriptionCard: some View {
        Card("Rapor açıklaması", icon: "text.alignleft") {
            TextEditor(text: $description)
                .scrollContentBackground(.hidden)
                .frame(minHeight: 130)
                .inputBox()

            if localAI {
                localAIRow
            }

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
                    let added = store.add(url: u, category: category, text: description, quote: tweetText.trimmed)
                    Haptics.success()
                    toast = added ? "Rapor sırasına eklendi" : "Bu tweet zaten sırada"
                }
            } label: {
                Label("Rapor sırasına ekle", systemImage: "text.badge.plus")
            }
            .buttonStyle(SecondaryButtonStyle())
            .disabled(cleanURL == nil || description.isEmpty)

            if let u = cleanURL, let url = URL(string: u) {
                Button {
                    copyToClipboard(description)
                    UIApplication.shared.open(url)
                } label: {
                    Label("Kopyala ve tweeti aç", systemImage: "arrow.up.right.square")
                }
                .buttonStyle(SecondaryButtonStyle())
                .disabled(description.isEmpty)
            }
        }
    }

    /// Rapor Zekâsı: başarı şansı + benzer kabul edilmiş rapordan öneri.
    @ViewBuilder
    private var localAIRow: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack {
                Label("Rapor Zekâsı", systemImage: "brain")
                    .font(.footnote.weight(.semibold))
                    .foregroundStyle(Color.indigo)
                Spacer()
                if let s = ai.score(text: tweetText, category: category) {
                    Text("Kabul şansı %\(Int(s * 100))")
                        .font(.caption.weight(.semibold))
                        .padding(.horizontal, 8)
                        .padding(.vertical, 3)
                        .background((s >= 0.6 ? Color.green : (s >= 0.4 ? Color.orange : Color.red)).opacity(0.18), in: Capsule())
                        .foregroundStyle(s >= 0.6 ? Color.green : (s >= 0.4 ? Color.orange : Color.red))
                } else {
                    Text("Öğreniyor: \(ai.labeled.count) sonuç (en az 2 kabul + 2 ret gerekir)")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                }
            }
            Button {
                if let s = ai.suggest(text: tweetText, category: category) {
                    description = s
                    toast = "Benzer kabul edilmiş rapordan öneri yazıldı"
                } else {
                    toast = "Henüz kabul edilmiş rapor yok"
                }
            } label: {
                Label("Benzer kabul edilmiş rapordan öner", systemImage: "wand.and.sparkles")
            }
            .buttonStyle(SecondaryButtonStyle())
            .disabled(tweetText.trimmed.isEmpty)
        }
    }

    // MARK: İşlemler

    private func run(_ work: @escaping () async throws -> Void) {
        job?.cancel()
        job = Task {
            busy = true
            do {
                try await work()
            } catch {
                if Task.isCancelled {
                    status = "İptal edildi"
                } else {
                    errorText = error.localizedDescription
                }
            }
            busy = false
        }
    }

    /// Panodan gelen tweet linkini alır ve otomatik çeker.
    private func consumePending() {
        guard let u = workspace.pendingURL else { return }
        workspace.pendingURL = nil
        urlText = u
        tweetText = ""
        description = ""
        verdict = nil
        run { try await fetchTweet() }
    }

    private func fetchTweet() async throws {
        guard let u = cleanURL else {
            throw AppError(message: "Geçerli bir tweet linki gir.")
        }
        status = "Tweet çekiliyor…"
        let t = try await XClient.fetchTweet(url: u)
        tweetText = t.text
        Haptics.success()
        toast = "Tweet metni alındı"
    }

    private func evaluate() async throws {
        guard let u = cleanURL else {
            throw AppError(message: "Geçerli bir tweet linki gir.")
        }
        guard !tweetText.trimmed.isEmpty else {
            throw AppError(message: "Tweet metni boş. Çek veya elle yapıştır.")
        }
        status = "\(provider.shortName) değerlendiriyor…"
        let reply = try await AIClient.completeSmart(
            primary: provider,
            system: PromptBuilder.system,
            user: PromptBuilder.verdict(
                url: u,
                text: tweetText,
                category: nil,
                lang: lang,
                hint: localAI ? ai.fewShotBlock() : ""
            )
        )
        try apply(reply)
    }

    private func apply(_ reply: String) throws {
        guard let v = Parser.verdict(from: reply) else {
            throw AppError(message: "Yanıtta JSON bulunamadı. Yanıtın tamamını kopyaladığından emin ol.")
        }
        verdict = v
        reason = v.reason
        if v.violates {
            category = v.category
            description = v.description
        }
        Haptics.success()
        toast = v.violates ? "Olası ihlal bulundu, açıklama hazır" : "İhlal bulunmadı"
    }

    private func sendWeb() {
        guard let u = cleanURL, !tweetText.trimmed.isEmpty else {
            errorText = "Tweet metni boş. Çek veya elle yapıştır."
            return
        }
        let prompt = PromptBuilder.system + "\n\n"
            + PromptBuilder.verdict(
                url: u,
                text: tweetText,
                category: nil,
                lang: lang,
                hint: localAI ? ai.fewShotBlock() : ""
            )
        let opened = Redirect.open(provider: provider, prompt: prompt)
        toast = opened
            ? "Prompt kopyalandı. \(provider.shortName) açılıyor…"
            : "Prompt kopyalandı. \(provider.shortName) sohbetine yapıştır."
    }

    private func pasteReply() {
        do {
            try apply(UIPasteboard.general.string ?? "")
        } catch {
            errorText = error.localizedDescription
        }
    }
}
