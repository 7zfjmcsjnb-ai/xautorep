import SwiftUI
import UIKit
import UniformTypeIdentifiers

struct StepSession: Identifiable {
    let id = UUID()
    let ids: [UUID]
    let index: Int
}

// MARK: - Rapor sırası

struct HistoryView: View {
    enum Filter: String, CaseIterable, Identifiable {
        case all = "Hepsi"
        case pending = "Bekleyen"
        case awaiting = "Sonuç bekleyen"
        case done = "Sonuçlanan"
        var id: String { rawValue }
    }

    @EnvironmentObject private var store: HistoryStore
    @State private var filter: Filter = .pending
    @State private var toast: String?
    @State private var session: StepSession?
    @State private var query = ""

    private var filtered: [ReportItem] { base.filter(matches) }

    private func matches(_ item: ReportItem) -> Bool {
        let q = query.trimmed.lowercased()
        if q.isEmpty { return true }
        return item.text.lowercased().contains(q)
            || item.tweetURL.lowercased().contains(q)
            || (item.quote ?? "").lowercased().contains(q)
    }

    private var base: [ReportItem] {
        switch filter {
        case .all: return store.items
        case .pending: return store.items.filter { !$0.done }
        case .awaiting: return store.items.filter { $0.done && $0.outcome == nil }
        case .done: return store.items.filter { $0.outcome != nil }
        }
    }

    private var pending: [ReportItem] { store.items.filter { !$0.done } }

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

                if !pending.isEmpty {
                    Button {
                        session = StepSession(ids: pending.map { $0.id }, index: 0)
                    } label: {
                        Label("Sırayı başlat (\(pending.count) bekleyen)", systemImage: "play.fill")
                    }
                    .buttonStyle(PrimaryButtonStyle())
                    .padding(.horizontal, 16)
                }

                if filtered.isEmpty {
                    VStack(spacing: 10) {
                        Spacer()
                        Image(systemName: "tray")
                            .font(.system(size: 44))
                            .foregroundStyle(.secondary)
                        Text("Burada henüz bir şey yok")
                            .font(.headline)
                        Text("Hesap veya Tweet sekmesinde hazırladığın raporları\n“Rapor sırasına ekle” ile buraya ekleyebilirsin.")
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
                                .contentShape(Rectangle())
                                .onTapGesture {
                                    let ids = filtered.map { $0.id }
                                    let idx = ids.firstIndex(of: item.id) ?? 0
                                    session = StepSession(ids: ids, index: idx)
                                }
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
                                        store.setOutcome(item.id, Outcome.accepted)
                                        toast = "Kabul edildi olarak kaydedildi. Zekâ öğreniyor"
                                    } label: {
                                        Label("X kabul etti", systemImage: "checkmark.circle")
                                    }
                                    Button {
                                        store.setOutcome(item.id, Outcome.rejected)
                                        toast = "Reddedildi olarak kaydedildi. Zekâ öğreniyor"
                                    } label: {
                                        Label("X reddetti", systemImage: "xmark.circle")
                                    }
                                    if item.outcome != nil {
                                        Button {
                                            store.setOutcome(item.id, nil)
                                        } label: {
                                            Label("Sonucu temizle", systemImage: "arrow.uturn.backward")
                                        }
                                    }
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
            .navigationTitle("Rapor sırası")
            .searchable(text: $query, prompt: "Ara")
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
            .sheet(item: $session) { s in
                ReportStepView(ids: s.ids, index: s.index)
                    .environmentObject(store)
            }
        }
    }
}

struct HistoryRow: View {
    @EnvironmentObject private var store: HistoryStore
    let item: ReportItem

    private var statusText: String {
        if item.outcome == Outcome.accepted { return "X kabul etti" }
        if item.outcome == Outcome.rejected { return "X reddetti" }
        return item.done ? "Sonuç bekliyor" : "Bekliyor"
    }

    private var statusColor: Color {
        if item.outcome == Outcome.accepted { return .green }
        if item.outcome == Outcome.rejected { return .red }
        return item.done ? .blue : .orange
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack {
                Label(item.category.rawValue, systemImage: item.category.icon)
                    .font(.footnote.weight(.semibold))
                    .foregroundStyle(Color.indigo)
                Spacer()
                Text(statusText)
                    .font(.caption.weight(.semibold))
                    .padding(.horizontal, 8)
                    .padding(.vertical, 3)
                    .background(statusColor.opacity(0.18), in: Capsule())
                    .foregroundStyle(statusColor)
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

            if item.done && item.outcome == nil {
                HStack(spacing: 8) {
                    Button {
                        store.setOutcome(item.id, Outcome.accepted)
                        Haptics.success()
                    } label: {
                        Label("Kabul edildi", systemImage: "checkmark")
                    }
                    .buttonStyle(SecondaryButtonStyle())

                    Button {
                        store.setOutcome(item.id, Outcome.rejected)
                        Haptics.success()
                    } label: {
                        Label("Reddedildi", systemImage: "xmark")
                    }
                    .buttonStyle(SecondaryButtonStyle())
                }
            }
        }
        .padding(14)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 16, style: .continuous))
    }
}

// MARK: - Adım adım rapor ekranı

struct ReportStepView: View {
    @EnvironmentObject private var store: HistoryStore
    @Environment(\.dismiss) private var dismiss

    let ids: [UUID]
    @State var index: Int
    @State private var text = ""
    @State private var toast: String?

    private var item: ReportItem? {
        guard index < ids.count else { return nil }
        return store.items.first { $0.id == ids[index] }
    }

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(spacing: 16) {
                    if let item = item {
                        VStack(spacing: 6) {
                            ProgressView(value: Double(index + 1), total: Double(max(ids.count, 1)))
                            Text("\(index + 1) / \(ids.count)")
                                .font(.footnote)
                                .foregroundStyle(.secondary)
                        }

                        Card("Tweet", icon: "quote.bubble") {
                            if let q = item.quote, !q.isEmpty {
                                Text(q).font(.subheadline)
                            }
                            Text(item.tweetURL)
                                .font(.caption)
                                .foregroundStyle(.secondary)
                        }

                        Card("X'te şunu seç", icon: "list.bullet") {
                            Label(item.category.rawValue, systemImage: item.category.icon)
                                .font(.subheadline.weight(.semibold))
                                .foregroundStyle(Color.indigo)
                            Text("Tweet → ⋯ menüsü → Gönderiyi bildir → kategoriyi seç → açıklama alanına yapıştır")
                                .font(.footnote)
                                .foregroundStyle(.secondary)
                        }

                        Card("Açıklama", icon: "text.alignleft") {
                            TextEditor(text: $text)
                                .scrollContentBackground(.hidden)
                                .frame(minHeight: 120)
                                .inputBox()
                            HStack {
                                CounterRing(count: text.count, limit: 250)
                                Spacer()
                                if text.count > 250 {
                                    Button {
                                        text = text.shortened(to: 250)
                                    } label: {
                                        Label("Kısalt", systemImage: "scissors")
                                    }
                                    .buttonStyle(SecondaryButtonStyle())
                                    .frame(width: 110)
                                }
                            }
                        }

                        VStack(spacing: 10) {
                            Button {
                                store.update(item.id, text: text)
                                copyToClipboard(text)
                                if let url = URL(string: item.tweetURL) {
                                    UIApplication.shared.open(url)
                                }
                                toast = "Açıklama kopyalandı"
                            } label: {
                                Label("Kopyala ve tweeti aç", systemImage: "arrow.up.right.square")
                            }
                            .buttonStyle(PrimaryButtonStyle())

                            HStack(spacing: 8) {
                                Button {
                                    store.markDone(item.id)
                                    advance()
                                } label: {
                                    Label("Raporladım", systemImage: "checkmark")
                                }
                                .buttonStyle(SecondaryButtonStyle())

                                Button {
                                    advance()
                                } label: {
                                    Label("Atla", systemImage: "forward")
                                }
                                .buttonStyle(SecondaryButtonStyle())
                            }
                        }
                    } else {
                        VStack(spacing: 10) {
                            Image(systemName: "checkmark.seal.fill")
                                .font(.system(size: 52))
                                .foregroundStyle(Color.green)
                            Text("Sıra bitti").font(.title3.weight(.bold))
                            Button("Kapat") { dismiss() }
                                .buttonStyle(PrimaryButtonStyle())
                        }
                        .padding(.top, 60)
                    }
                }
                .padding(16)
            }
            .scrollDismissesKeyboard(.interactively)
            .background(AppBackground())
            .navigationTitle("Rapor sırası")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .navigationBarLeading) {
                    Button("Kapat") { dismiss() }
                }
            }
            .toast($toast)
            .onAppear { load() }
            .onChange(of: index) { _ in load() }
            .onChange(of: text) { newValue in
                if let item = item { store.update(item.id, text: newValue) }
            }
        }
    }

    private func load() {
        text = item?.text ?? ""
    }

    private func advance() {
        Haptics.success()
        index += 1
    }
}

// MARK: - Arşiv

struct ArchiveView: View {
    @EnvironmentObject private var workspace: Workspace

    @State private var files: [URL] = []
    @State private var toast: String?
    @State private var showImporter = false

    var body: some View {
        NavigationStack {
            List {
                if files.isEmpty {
                    VStack(spacing: 10) {
                        Image(systemName: "externaldrive")
                            .font(.system(size: 40))
                            .foregroundStyle(.secondary)
                        Text("Arşiv boş").font(.headline)
                        Text("Hesap sekmesinde tweet çektiğinde JSON, CSV ve TXT dosyaları burada görünür.")
                            .font(.footnote)
                            .multilineTextAlignment(.center)
                            .foregroundStyle(.secondary)
                    }
                    .frame(maxWidth: .infinity)
                    .padding(.vertical, 40)
                    .listRowBackground(Color.clear)
                } else {
                    ForEach(files, id: \.self) { url in
                        row(url)
                            .listRowBackground(Color.clear)
                            .swipeActions(edge: .trailing) {
                                Button(role: .destructive) {
                                    Archive.delete(url)
                                    reload()
                                } label: {
                                    Label("Sil", systemImage: "trash")
                                }
                            }
                            .contextMenu {
                                ShareLink(item: url) {
                                    Label("Paylaş / kaydet", systemImage: "square.and.arrow.up")
                                }
                                if url.pathExtension == "json" {
                                    Button {
                                        load(url)
                                    } label: {
                                        Label("Analiz için yükle", systemImage: "tray.and.arrow.down")
                                    }
                                }
                            }
                    }
                }

                Section {
                    Text("Dosyalar uygulamasında da görünebilir: Dosyalar → Bu iPhone'da → ReportHelper → Arsiv.")
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                        .listRowBackground(Color.clear)
                }
            }
            .listStyle(.insetGrouped)
            .scrollContentBackground(.hidden)
            .background(AppBackground())
            .navigationTitle("Arşiv")
            .toolbar {
                ToolbarItem(placement: .navigationBarTrailing) {
                    Button {
                        showImporter = true
                    } label: {
                        Image(systemName: "square.and.arrow.down")
                    }
                }
            }
            .fileImporter(
                isPresented: $showImporter,
                allowedContentTypes: [.json, .plainText, .commaSeparatedText],
                allowsMultipleSelection: false
            ) { result in
                importFile(result)
            }
            .toast($toast)
            .onAppear { reload() }
            .refreshable { reload() }
        }
    }

    private func row(_ url: URL) -> some View {
        let ext = url.pathExtension.lowercased()
        let icon = ext == "json" ? "curlybraces" : (ext == "csv" ? "tablecells" : "doc.text")
        let size = (try? url.resourceValues(forKeys: [.fileSizeKey]))?.fileSize ?? 0
        return HStack(spacing: 12) {
            Image(systemName: icon)
                .font(.title3)
                .foregroundStyle(Color.indigo)
                .frame(width: 32)
            VStack(alignment: .leading, spacing: 2) {
                Text(url.lastPathComponent)
                    .font(.subheadline.weight(.semibold))
                    .lineLimit(1)
                Text(ByteCountFormatter.string(fromByteCount: Int64(size), countStyle: .file))
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }
            Spacer()
            ShareLink(item: url) {
                Image(systemName: "square.and.arrow.up")
            }
            .buttonStyle(.borderless)
        }
        .contentShape(Rectangle())
        .onTapGesture {
            if ext == "json" { load(url) }
        }
    }

    private func reload() {
        files = Archive.files()
    }

    /// Dosyalar uygulamasından JSON arşivi veya içinde tweet linkleri olan metin/CSV dosyası alır.
    private func importFile(_ result: Result<[URL], Error>) {
        guard case .success(let urls) = result, let url = urls.first else { return }
        let scoped = url.startAccessingSecurityScopedResource()
        defer { if scoped { url.stopAccessingSecurityScopedResource() } }

        if url.pathExtension.lowercased() == "json", let tweets = Archive.load(url) {
            workspace.tweets = tweets
            workspace.username = tweets.first?.username ?? ""
            workspace.findings = []
            workspace.selectedTab = 0
            Haptics.success()
            return
        }
        guard let text = try? String(contentsOf: url, encoding: .utf8) else {
            toast = "Dosya okunamadı"
            return
        }
        workspace.pendingLinks = text
        workspace.selectedTab = 0
    }

    private func load(_ url: URL) {
        guard let tweets = Archive.load(url) else {
            toast = "Dosya okunamadı"
            return
        }
        workspace.tweets = tweets
        workspace.username = tweets.first?.username ?? ""
        workspace.findings = []
        workspace.selectedTab = 0
        Haptics.success()
    }
}
