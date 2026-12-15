import SwiftUI

@main
struct ReportHelperApp: App {
    @StateObject private var store = HistoryStore()
    @StateObject private var workspace = Workspace()

    var body: some Scene {
        WindowGroup {
            ContentView()
                .environmentObject(store)
                .environmentObject(workspace)
        }
    }
}

struct ContentView: View {
    @EnvironmentObject private var workspace: Workspace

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
    }
}
