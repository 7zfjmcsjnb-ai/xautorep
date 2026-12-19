import SwiftUI
import UIKit

struct ScanView: View {
    @EnvironmentObject private var workspace: Workspace
    @EnvironmentObject private var store: HistoryStore
    @EnvironmentObject private var ai: LocalAI

    @AppStorage("localAI") private var localAI = true
    @AppStorage("lang") private var langRaw = ReportLanguage.tr.rawValue
    @AppStorage("mode") private var mode = "api"
    @AppStorage("provider") private var providerRaw = AIProvider.openai.rawValue
    @AppStorage("scanLimit") private var limit = 100
    @AppStorage("incReplies") private var includeReplies = true
    @AppStorage("incRetweets") private var includeRetweets = false

    @State private var username = ""
    @State private var topics: Set<ScanTopic> = Set(ScanTopic.allCases)
    @State private var busy = false
    @State private var status = ""
    @State private var job: Task<Void, Never>?
    @State private var toast: String?
    @State private var errorText: String?
    @State private var webIndex = 0
    @State private var lastFile: URL?
    @State private var linksText = ""

    private var provider: AIProvider { AIProvider(rawValue: providerRaw) ?? .openai }
    private var lang: ReportLanguage { ReportLanguage(rawValue: langRaw) ?? .tr }
    private var useAPI: Bool { mode == "api" }

    private var cleanName: String {
        username.trimmed.filter { $0.isLetter || $0.isNumber || $0 == "_" }
    }

    private var selectedCount: Int {
        workspace.findings.filter { $0.selected }.count
    }

    private var webBatches: [[TweetRecord]] {
        let all = workspace.tweets
        var out: [[TweetRecord]] = []
        var i = 0
        while i < all.count {
            out.append(Array(all[i..<min(i + 15, all.count)]))
            i += 15
        }
        return out
    }

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(spacing: 16) {
                    HeroHeader(
                        icon: "person.text.rectangle",
                        title: "Hesap analizi",
                        subtitle: "Tweetleri çek, arşivle, ihlalleri bul"
                    )

                    accountCard
                    importCard
                    topicsCard
                    modeCard

                    if busy {
                        BusyBanner(text: status) { job?.cancel() }
                    }

                    actionButtons

                    if !workspace.tweets.isEmpty {
                        tweetsCard
                    }

                    if !workspace.findings.isEmpty {
                        findingsSection
                    }

                    Text("Yapay zekâ hata yapabilir. Raporlamadan önce her tweeti kendin aç ve kontrol et. Uygulama rapor göndermez; gönderme adımı sende kalır.")
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                        .multilineTextAlignment(.center)
                        .padding(.horizontal, 8)
                }
                .padding(16)
            }
            .scrollDismissesKeyboard(.interactively)
            .background(AppBackground())
            .navigationTitle("Hesap")
            .toast($toast)
            .errorAlert($errorText)
            .onAppear {
                if username.isEmpty { username = workspace.username }
                consumeLinks()
            }
            .onChange(of: workspace.pendingLinks) { _ in consumeLinks() }
        }
    }

    // MARK: Kartlar

    private var accountCard: some View {
        Card("Hesap", icon: "at") {
            HStack(spacing: 8) {
                Text("@").foregroundStyle(.secondary)
                TextField("kullaniciadi", text: $username)
                    .textInputAutocapitalization(.never)
                    .autocorrectionDisabled()
            }
            .inputBox()

            HStack {
                Text("Çekilecek tweet sayısı").font(.subheadline)
                Spacer()
                Picker("Sayı", selection: $limit) {
                    ForEach([50, 100, 200, 500, 1000, 3200], id: \.self) { n in
                        Text("\(n)").tag(n)
                    }
                }
                .pickerStyle(.menu)
            }
            Toggle("Yanıtları dahil et", isOn: $includeReplies)
            Toggle("Retweetleri dahil et", isOn: $includeRetweets)
        }
    }

    private var importCard: some View {
        Card("Linklerden içe aktar (ücretsiz)", icon: "link.badge.plus") {
            TextEditor(text: $linksText)
                .scrollContentBackground(.hidden)
                .frame(minHeight: 100)
                .inputBox()
            Text("Tweet linklerini alt alta yapıştır. Herkese açık oEmbed ile çekilir, X API kredisi gerekmez. Silinmiş veya korumalı tweetler çekilemez.")
                .font(.footnote)
                .foregroundStyle(.secondary)
            HStack(spacing: 8) {
                Button {
                    linksText = UIPasteboard.general.string ?? ""
                } label: {
                    Label("Yapıştır", systemImage: "doc.on.clipboard")
                }
                .buttonStyle(SecondaryButtonStyle())

                Button {
                    run { try await doImportLinks() }
                } label: {
                    Label("İçe aktar", systemImage: "arrow.down.circle")
                }
                .buttonStyle(SecondaryButtonStyle())
                .disabled(busy || linksText.trimmed.isEmpty)
            }
        }
    }

    private var topicsCard: some View {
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
        }
    }

    private var modeCard: some View {
        Card("Yapay zekâ", icon: "sparkles") {
            HStack {
                VStack(alignment: .leading, spacing: 2) {
                    Text(provider.name).font(.subheadline.weight(.semibold))
                    Text(useAPI ? "Otomatik (API)" : "Yönlendirme (kopyala-yapıştır)")
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                }
                Spacer()
                Button("Değiştir") { workspace.selectedTab = 4 }
                    .font(.subheadline.weight(.semibold))
            }
        }
    }

    private var tweetsCard: some View {
        Card("Çekilen tweetler", icon: "tray.full") {
            Text("\(workspace.tweets.count) tweet · @\(workspace.username)")
                .font(.subheadline.weight(.semibold))
            if let first = workspace.tweets.first {
                Text(first.text)
                    .font(.footnote)
                    .foregroundStyle(.secondary)
                    .lineLimit(3)
            }
            if let file = lastFile {
                ShareLink(item: file) {
                    Label("JSON dosyasını paylaş / kaydet", systemImage: "square.and.arrow.up")
                }
                .buttonStyle(SecondaryButtonStyle())
            }
        }
    }

    // MARK: Düğmeler

    @ViewBuilder
    private var actionButtons: some View {
        VStack(spacing: 10) {
            if useAPI {
                Button {
                    run {
                        try await doFetch()
                        try await doAnalyze()
                    }
                } label: {
                    Label("Hepsini otomatik yap", systemImage: "wand.and.stars")
                }
                .buttonStyle(PrimaryButtonStyle())
                .disabled(busy || cleanName.isEmpty || topics.isEmpty)

                HStack(spacing: 8) {
                    Button {
                        run { try await doFetch() }
                    } label: {
                        Label("Çek + arşivle", systemImage: "arrow.down.circle")
                    }
                    .buttonStyle(SecondaryButtonStyle())
                    .disabled(busy || cleanName.isEmpty)

                    Button {
                        run { try await doAnalyze() }
                    } label: {
                        Label("Analiz et", systemImage: "sparkle.magnifyingglass")
                    }
                    .buttonStyle(SecondaryButtonStyle())
                    .disabled(busy || workspace.tweets.isEmpty || topics.isEmpty)
                }
            } else {
                Button {
                    run {
                        try await doFetch()
                        webIndex = 0
                        sendWebBatch()
                    }
                } label: {
                    Label("Çek ve \(provider.shortName)'a gönder", systemImage: "wand.and.stars")
                }
                .buttonStyle(PrimaryButtonStyle())
                .disabled(busy || cleanName.isEmpty || topics.isEmpty)

                HStack(spacing: 8) {
                    Button {
                        sendWebBatch()
                    } label: {
                        Label(webLabel, systemImage: "paperplane")
                    }
                    .buttonStyle(SecondaryButtonStyle())
                    .disabled(busy || workspace.tweets.isEmpty || topics.isEmpty)

                    Button {
                        pasteAndParse()
                    } label: {
                        Label("Cevabı yapıştır", systemImage: "doc.on.clipboard")
                    }
                    .buttonStyle(SecondaryButtonStyle())
                    .disabled(busy || workspace.tweets.isEmpty)
                }
            }
        }
    }

    private var webLabel: String {
        let n = webBatches.count
        if n == 0 { return "Parçayı gönder" }
        return "Parça \(min(webIndex + 1, n))/\(n) gönder"
    }

    // MARK: Bulunanlar

    private var findingsSection: some View {
        VStack(spacing: 12) {
            HStack {
                Text("İşaretlenenler (\(workspace.findings.count))")
                    .font(.headline)
                Spacer()
                Button(selectedCount == workspace.findings.count ? "Hiçbiri" : "Tümü") {
                    let all = selectedCount != workspace.findings.count
                    for i in workspace.findings.indices {
                        workspace.findings[i].selected = all
                    }
                }
                .font(.subheadline.weight(.semibold))
            }
            .padding(.horizontal, 4)

            if localAI && ai.ready {
                Button {
                    workspace.findings.sort {
                        (ai.score(text: $0.tweet.text, category: $0.category) ?? 0)
                            > (ai.score(text: $1.tweet.text, category: $1.category) ?? 0)
                    }
                } label: {
                    Label("Başarı şansına göre sırala", systemImage: "arrow.up.arrow.down")
                }
                .buttonStyle(SecondaryButtonStyle())
            }

            ForEach($workspace.findings) { $f in
                FindingCard(
                    finding: $f,
                    score: localAI ? ai.score(text: f.tweet.text, category: f.category) : nil
                )
            }

            Button {
                queueSelected()
            } label: {
                Label("Seçilenleri rapor sırasına ekle (\(selectedCount))", systemImage: "text.badge.plus")
            }
            .buttonStyle(PrimaryButtonStyle())
            .disabled(selectedCount == 0)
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

    private func doFetch() async throws {
        status = "Kullanıcı aranıyor…"
        let name = cleanName
        let result = try await XClient.fetchTimeline(
            username: name,
            limit: limit,
            includeReplies: includeReplies,
            includeRetweets: includeRetweets
        ) { status = $0 }
        workspace.username = name
        workspace.tweets = result.tweets
        workspace.findings = []
        webIndex = 0
        lastFile = Archive.save(username: name, tweets: result.tweets)
        Haptics.success()
        toast = "\(result.tweets.count) tweet arşivlendi"
        if let note = result.note { errorText = note }
    }

    /// Dosyadan gelen linkleri otomatik içe aktarır.
    private func consumeLinks() {
        guard let t = workspace.pendingLinks else { return }
        workspace.pendingLinks = nil
        linksText = t
        run { try await doImportLinks() }
    }

    private func extractTweetURLs(_ text: String) -> [String] {
        var seen = Set<String>()
        var out: [String] = []
        guard let re = try? NSRegularExpression(pattern: "https?://[^\\s\"'<>,\\])]+") else { return [] }
        let ns = text as NSString
        for m in re.matches(in: text, range: NSRange(location: 0, length: ns.length)) {
            let raw = ns.substring(with: m.range)
            if let u = cleanTweetURL(raw), !seen.contains(u) {
                seen.insert(u)
                out.append(u)
            }
        }
        return Array(out.prefix(100))
    }

    /// Yapıştırılan tweet linklerini tek tek çeker (token/kredi yoksa oEmbed kullanılır).
    private func doImportLinks() async throws {
        let urls = extractTweetURLs(linksText)
        guard !urls.isEmpty else {
            throw AppError(message: "Geçerli tweet linki bulunamadı.")
        }
        var out: [TweetRecord] = []
        var failed = 0
        for (i, u) in urls.enumerated() {
            try Task.checkCancellation()
            status = "Tweet çekiliyor \(i + 1)/\(urls.count)…"
            do {
                out.append(try await XClient.fetchTweet(url: u))
            } catch {
                failed += 1
            }
        }
        guard !out.isEmpty else {
            throw AppError(message: "Hiçbir tweet çekilemedi (silinmiş veya korumalı olabilir).")
        }
        let name = out.first?.username ?? "karisik"
        workspace.username = name
        workspace.tweets = out
        workspace.findings = []
        webIndex = 0
        lastFile = Archive.save(username: name, tweets: out)
        Haptics.success()
        toast = "\(out.count) tweet içe aktarıldı"
        if failed > 0 { errorText = "\(failed) link çekilemedi." }
    }

    private func doAnalyze() async throws {
        guard !workspace.tweets.isEmpty else {
            throw AppError(message: "Önce tweetleri çek veya Arşiv sekmesinden bir dosya yükle.")
        }
        let found = try await Analyzer.analyze(
            tweets: workspace.tweets,
            topics: topics,
            lang: lang,
            provider: provider,
            hint: localAI ? ai.fewShotBlock() : ""
        ) { status = $0 }
        workspace.findings = found
        Haptics.success()
        toast = found.isEmpty ? "İhlal içeren tweet bulunamadı" : "\(found.count) tweet işaretlendi"
    }

    private func sendWebBatch() {
        let batches = webBatches
        guard webIndex < batches.count else {
            toast = "Tüm parçalar tamamlandı"
            return
        }
        let prompt = PromptBuilder.system + "\n\n"
            + PromptBuilder.analysis(
                tweets: batches[webIndex],
                topics: topics,
                lang: lang,
                hint: localAI ? ai.fewShotBlock() : ""
            )
        let opened = Redirect.open(provider: provider, prompt: prompt)
        toast = opened
            ? "Prompt kopyalandı. \(provider.shortName) açılıyor…"
            : "Prompt kopyalandı. \(provider.shortName) sohbetine yapıştır."
    }

    private func pasteAndParse() {
        let text = UIPasteboard.general.string ?? ""
        guard Parser.hasArray(text) else {
            errorText = "Panodaki metinde JSON bulunamadı. Yapay zekânın cevabını tamamen kopyaladığından emin ol."
            return
        }
        let found = Parser.findings(from: text, tweets: workspace.tweets)
        var added = 0
        for f in found where !workspace.findings.contains(where: { $0.id == f.id }) {
            workspace.findings.append(f)
            added += 1
        }
        webIndex += 1
        Haptics.success()
        let remaining = webBatches.count - webIndex
        if remaining > 0 {
            toast = "\(added) tweet eklendi. Sıradaki parça: \(webIndex + 1)/\(webBatches.count)"
        } else {
            toast = "\(added) tweet eklendi. Tüm parçalar bitti"
        }
    }

    private func queueSelected() {
        var added = 0
        for f in workspace.findings where f.selected {
            if store.add(url: f.tweet.url, category: f.category, text: f.description, quote: f.tweet.text) {
                added += 1
            }
        }
        Haptics.success()
        toast = "\(added) kayıt sıraya eklendi"
        if added > 0 { workspace.selectedTab = 3 }
    }
}

// MARK: - Bulunan tweet kartı

struct FindingCard: View {
    @Binding var finding: Finding
    let score: Double?

    private var scoreColor: Color {
        guard let s = score else { return .secondary }
        if s >= 0.6 { return .green }
        if s >= 0.4 { return .orange }
        return .red
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack(spacing: 10) {
                Button {
                    finding.selected.toggle()
                } label: {
                    Image(systemName: finding.selected ? "checkmark.circle.fill" : "circle")
                        .font(.title3)
                        .foregroundStyle(finding.selected ? Color.indigo : Color.secondary)
                }
                .buttonStyle(.plain)

                Menu {
                    Picker("Kategori", selection: $finding.category) {
                        ForEach(ReportCategory.allCases) { c in
                            Label(c.rawValue, systemImage: c.icon).tag(c)
                        }
                    }
                } label: {
                    Label(finding.category.rawValue, systemImage: finding.category.icon)
                        .font(.footnote.weight(.semibold))
                }

                Spacer()
                if let s = score {
                    Text("Şans %\(Int(s * 100))")
                        .font(.caption.weight(.semibold))
                        .padding(.horizontal, 8)
                        .padding(.vertical, 3)
                        .background(scoreColor.opacity(0.18), in: Capsule())
                        .foregroundStyle(scoreColor)
                }
                Text("@\(finding.tweet.username)")
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }

            Text(finding.tweet.text)
                .font(.subheadline)
                .lineLimit(8)

            if !finding.reason.isEmpty {
                Text("Gerekçe: \(finding.reason)")
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }

            TextField("Rapor açıklaması", text: $finding.description, axis: .vertical)
                .lineLimit(2...6)
                .inputBox()

            HStack {
                CounterRing(count: finding.description.count, limit: 250)
                Spacer()
                if let url = URL(string: finding.tweet.url) {
                    Button {
                        UIApplication.shared.open(url)
                    } label: {
                        Label("Tweeti aç", systemImage: "arrow.up.right.square")
                    }
                    .buttonStyle(SecondaryButtonStyle())
                    .frame(width: 140)
                }
            }
        }
        .padding(14)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 18, style: .continuous))
    }
}
