import SwiftUI
import UIKit

@main
struct ReportHelperApp: App {
    @StateObject private var store = HistoryStore()
    @StateObject private var workspace = Workspace()
    @StateObject private var ai = LocalAI()

    var body: some Scene {
        WindowGroup {
            ContentView()
                .environmentObject(store)
                .environmentObject(workspace)
                .environmentObject(ai)
        }
    }
}

struct ContentView: View {
    @EnvironmentObject private var workspace: Workspace
    @EnvironmentObject private var store: HistoryStore
    @EnvironmentObject private var ai: LocalAI
    @Environment(\.scenePhase) private var scenePhase

    @State private var clipHint = false
    @State private var lastClipCount = -1

    var body: some View {
        TabView(selection: $workspace.selectedTab) {
            ScanView()
                .tabItem { Label("Hesap", systemImage: "person.text.rectangle") }
                .tag(0)
            TweetView()
                .tabItem { Label("Tweet", systemImage: "link") }
                .tag(1)
            ArchiveView()
                .tabItem { Label("Arşiv", systemImage: "externaldrive") }
                .tag(2)
            HistoryView()
                .tabItem { Label("Sıra", systemImage: "checklist") }
                .tag(3)
            SettingsView()
                .tabItem { Label("Ayarlar", systemImage: "gearshape") }
                .tag(4)
        }
        .tint(.indigo)
        .overlay(alignment: .top) {
            if clipHint {
                clipBanner
            }
        }
        .onAppear {
            ai.rebuild(items: store.items)
            checkClipboard()
        }
        .onChange(of: store.items) { newItems in
            ai.rebuild(items: newItems)
        }
        .onChange(of: scenePhase) { phase in
            if phase == .active { checkClipboard() }
        }
    }

    // MARK: Panodaki tweet linki

    private var clipBanner: some View {
        HStack(spacing: 10) {
            Image(systemName: "doc.on.clipboard")
                .foregroundStyle(Color.indigo)
            Text("Panoda bir link var. Tweet ise içe aktar.")
                .font(.footnote.weight(.semibold))
            Spacer()
            Button("Aktar") { importClipboard() }
                .font(.footnote.weight(.bold))
            Button {
                dismissClip()
            } label: {
                Image(systemName: "xmark")
                    .font(.footnote.weight(.bold))
            }
        }
        .padding(12)
        .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 14, style: .continuous))
        .padding(.horizontal, 16)
        .padding(.top, 8)
        .transition(.move(edge: .top).combined(with: .opacity))
    }

    /// Panoyu okumadan (izin sorusu çıkmadan) içinde web adresi olup olmadığına bakar.
    private func checkClipboard() {
        let count = UIPasteboard.general.changeCount
        if count == lastClipCount { return }
        UIPasteboard.general.detectPatterns(for: [.probableWebURL]) { result in
            if case .success(let found) = result, found.contains(.probableWebURL) {
                DispatchQueue.main.async {
                    lastClipCount = count
                    withAnimation { clipHint = true }
                }
            }
        }
    }

    private func importClipboard() {
        let text = UIPasteboard.general.string ?? ""
        let link = text
            .components(separatedBy: .whitespacesAndNewlines)
            .compactMap { cleanTweetURL($0) }
            .first
        dismissClip()
        if let u = link {
            workspace.pendingURL = u
            workspace.selectedTab = 1
        }
    }

    private func dismissClip() {
        lastClipCount = UIPasteboard.general.changeCount
        withAnimation { clipHint = false }
    }
}
