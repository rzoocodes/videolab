// VideoLab menu-bar utility: runs the upload page in the background, starts new videos,
// shows render progress, notifies when a video is done.
import AppKit
import Network
import Photos
import ServiceManagement
import UserNotifications

let PORT = 8000
let BASE = "http://127.0.0.1:\(PORT)"
let HOME = FileManager.default.homeDirectoryForCurrentUser
let REPO = HOME.appendingPathComponent("Workspace/FromZero/videolab")
let PROJECTS = REPO.appendingPathComponent("projects")
let VIDEOLAB = REPO.appendingPathComponent(".venv/bin/videolab").path
let LABEL = "local.videolab"
let PLIST = HOME.appendingPathComponent("Library/LaunchAgents/\(LABEL).plist")
let LOG = HOME.appendingPathComponent("Library/Logs/videolab-ui.log")
let VIDEO_EXT: Set<String> = ["mp4", "mov", "m4v", "mkv", "avi", "insv", "lrv", "webm"]

struct Job: Decodable {
    let id: Int; let project: String; let label: String; let status: String
    let outputs: [String]; let error: String?; let last: String
}
struct Project: Decodable { let name: String; let type: String; let channel: String }

@discardableResult
func run(_ path: String, _ args: [String]) -> Int32 {
    let p = Process()
    p.executableURL = URL(fileURLWithPath: path)
    p.arguments = args
    p.standardOutput = FileHandle.nullDevice
    p.standardError = FileHandle.nullDevice
    do { try p.run(); p.waitUntilExit(); return p.terminationStatus } catch { return -1 }
}

func pretty(_ slug: String) -> String {
    let s = slug.replacingOccurrences(of: "-", with: " ")
    return s.prefix(1).uppercased() + s.dropFirst()
}

// MARK: - Photos bridge
// Library → Media → Photos Library in the VideoLab page. The Python server can't use PhotoKit, so this
// app serves the Mac's Photos on 127.0.0.1:8101 (this Mac only). Every request needs the random token
// written to ~/Library/Application Support/VideoLab/photos.token (readable only by this user).
final class PhotosBridge {
    let port: NWEndpoint.Port = 8101
    let token = UUID().uuidString + UUID().uuidString
    var listener: NWListener?
    let q = DispatchQueue(label: "videolab.photos", attributes: .concurrent)

    func start() {
        let dir = HOME.appendingPathComponent("Library/Application Support/VideoLab")
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        let tf = dir.appendingPathComponent("photos.token")
        FileManager.default.createFile(atPath: tf.path, contents: token.data(using: .utf8), attributes: [.posixPermissions: 0o600])
        let params = NWParameters.tcp
        params.requiredLocalEndpoint = .hostPort(host: "127.0.0.1", port: port)
        params.allowLocalEndpointReuse = true
        guard let l = try? NWListener(using: params) else { return }
        l.newConnectionHandler = { [weak self] c in
            guard let self = self else { return }
            c.start(queue: self.q)
            self.read(c, Data())
        }
        l.start(queue: q)
        listener = l
    }

    func read(_ c: NWConnection, _ buf: Data) {
        c.receive(minimumIncompleteLength: 1, maximumLength: 65536) { data, _, done, err in
            var b = buf
            if let d = data { b.append(d) }
            if let r = b.range(of: Data("\r\n\r\n".utf8)) {
                self.handle(c, String(decoding: b[..<r.lowerBound], as: UTF8.self))
            } else if done || err != nil || b.count > 65536 {
                c.cancel()
            } else {
                self.read(c, b)
            }
        }
    }

    func send(_ c: NWConnection, _ status: Int, _ type: String, _ body: Data) {
        let reason = [200: "OK", 400: "Bad Request", 403: "Forbidden", 404: "Not Found", 500: "Error"][status] ?? "Error"
        var out = Data("HTTP/1.1 \(status) \(reason)\r\nContent-Type: \(type)\r\nContent-Length: \(body.count)\r\nConnection: close\r\n\r\n".utf8)
        out.append(body)
        c.send(content: out, completion: .contentProcessed { _ in c.cancel() })
    }

    func json(_ c: NWConnection, _ v: Any, _ status: Int = 200) {
        let d = (try? JSONSerialization.data(withJSONObject: v)) ?? Data("{}".utf8)
        send(c, status, "application/json", d)
    }

    func fail(_ c: NWConnection, _ status: Int, _ msg: String) { send(c, status, "text/plain; charset=utf-8", Data(msg.utf8)) }

    var authName: String {
        switch PHPhotoLibrary.authorizationStatus(for: .readWrite) {
        case .authorized: return "authorized"
        case .limited: return "limited"
        case .denied: return "denied"
        case .restricted: return "restricted"
        default: return "notDetermined"
        }
    }
    var allowed: Bool { ["authorized", "limited"].contains(authName) }

    func handle(_ c: NWConnection, _ head: String) {
        let lines = head.components(separatedBy: "\r\n")
        let parts = (lines.first ?? "").split(separator: " ")
        guard parts.count >= 2 else { return fail(c, 400, "bad request") }
        let method = String(parts[0])
        let tok = lines.dropFirst().first { $0.lowercased().hasPrefix("x-token:") }?
            .dropFirst("x-token:".count).trimmingCharacters(in: .whitespaces)
        guard tok == token else { return fail(c, 403, "bad token") }
        let comps = URLComponents(string: "http://127.0.0.1" + parts[1])
        let path = comps?.path ?? "/"
        var qp: [String: String] = [:]
        for i in comps?.queryItems ?? [] { qp[i.name] = i.value ?? "" }

        switch (method, path) {
        case ("GET", "/status"):
            return json(c, ["auth": authName])
        case ("POST", "/authorize"):
            DispatchQueue.main.async {
                NSApp.activate(ignoringOtherApps: true)
                PHPhotoLibrary.requestAuthorization(for: .readWrite) { _ in self.json(c, ["auth": self.authName]) }
            }
            return
        default: break
        }
        guard allowed else { return fail(c, 403, "VideoLab isn't allowed to read Photos (System Settings → Privacy & Security → Photos).") }
        switch (method, path) {
        case ("GET", "/albums"): albums(c)
        case ("GET", "/assets"): assets(c, qp)
        case ("GET", "/thumb"): thumb(c, qp)
        case ("POST", "/export"): export(c, qp)
        default: fail(c, 404, "not found")
        }
    }

    func asset(_ id: String?) -> PHAsset? {
        guard let id = id, !id.isEmpty else { return nil }
        return PHAsset.fetchAssets(withLocalIdentifiers: [id], options: nil).firstObject
    }

    func albums(_ c: NWConnection) {
        var out: [[String: Any]] = []
        func add(_ col: PHAssetCollection, _ title: String? = nil) {
            let n = PHAsset.fetchAssets(in: col, options: nil).count
            if n > 0 { out.append(["id": col.localIdentifier, "title": title ?? col.localizedTitle ?? "Album", "count": n]) }
        }
        for sub in [PHAssetCollectionSubtype.smartAlbumFavorites, .smartAlbumVideos, .smartAlbumScreenshots, .smartAlbumSelfPortraits] {
            if let col = PHAssetCollection.fetchAssetCollections(with: .smartAlbum, subtype: sub, options: nil).firstObject { add(col) }
        }
        PHAssetCollection.fetchAssetCollections(with: .album, subtype: .any, options: nil).enumerateObjects { col, _, _ in add(col) }
        json(c, out)
    }

    func assets(_ c: NWConnection, _ qp: [String: String]) {
        let opts = PHFetchOptions()
        opts.sortDescriptors = [NSSortDescriptor(key: "creationDate", ascending: false)]
        switch qp["kind"] {
        case "video": opts.predicate = NSPredicate(format: "mediaType == %d", PHAssetMediaType.video.rawValue)
        case "image": opts.predicate = NSPredicate(format: "mediaType == %d", PHAssetMediaType.image.rawValue)
        default: opts.predicate = NSPredicate(format: "mediaType == %d OR mediaType == %d",
                                              PHAssetMediaType.video.rawValue, PHAssetMediaType.image.rawValue)
        }
        let res: PHFetchResult<PHAsset>
        if let id = qp["album"], !id.isEmpty {
            guard let col = PHAssetCollection.fetchAssetCollections(withLocalIdentifiers: [id], options: nil).firstObject
            else { return fail(c, 404, "album not found") }
            res = PHAsset.fetchAssets(in: col, options: opts)
        } else {
            res = PHAsset.fetchAssets(with: opts)
        }
        let off = max(0, Int(qp["offset"] ?? "") ?? 0), lim = min(300, max(1, Int(qp["limit"] ?? "") ?? 120))
        var items: [[String: Any]] = []
        if off < res.count {
            for i in off..<min(res.count, off + lim) {
                let a = res.object(at: i)
                items.append(["id": a.localIdentifier, "kind": a.mediaType == .video ? "video" : "image",
                              "w": a.pixelWidth, "h": a.pixelHeight, "duration": a.duration,
                              "date": Int(a.creationDate?.timeIntervalSince1970 ?? 0)])
            }
        }
        json(c, ["total": res.count, "items": items])
    }

    func thumb(_ c: NWConnection, _ qp: [String: String]) {
        guard let a = asset(qp["id"]) else { return fail(c, 404, "not found") }
        let s = CGFloat(min(1200, max(64, Int(qp["size"] ?? "") ?? 360)))
        let o = PHImageRequestOptions()
        o.deliveryMode = .highQualityFormat
        o.resizeMode = .fast
        o.isNetworkAccessAllowed = true
        PHImageManager.default().requestImage(for: a, targetSize: CGSize(width: s, height: s), contentMode: .aspectFill, options: o) { img, _ in
            guard let cg = img?.cgImage(forProposedRect: nil, context: nil, hints: nil),
                  let jpg = NSBitmapImageRep(cgImage: cg).representation(using: .jpeg, properties: [.compressionFactor: 0.8])
            else { return self.fail(c, 500, "no preview") }
            self.send(c, 200, "image/jpeg", jpg)
        }
    }

    func export(_ c: NWConnection, _ qp: [String: String]) {
        guard let a = asset(qp["id"]) else { return fail(c, 404, "not found") }
        // only into this repo's projects/ folder
        let dir = URL(fileURLWithPath: qp["dir"] ?? "").standardizedFileURL
        guard dir.path.hasPrefix(PROJECTS.standardizedFileURL.path + "/") else { return fail(c, 400, "bad folder") }
        let rs = PHAssetResource.assetResources(for: a)
        let want: [PHAssetResourceType] = a.mediaType == .video ? [.fullSizeVideo, .video] : [.fullSizePhoto, .photo]
        guard let r = want.lazy.compactMap({ t in rs.first { $0.type == t } }).first else { return fail(c, 500, "no original") }
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        let name = r.originalFilename.isEmpty ? "photo" : r.originalFilename
        var url = dir.appendingPathComponent(name)
        var k = 2
        while FileManager.default.fileExists(atPath: url.path) {
            url = dir.appendingPathComponent("\((name as NSString).deletingPathExtension) \(k).\((name as NSString).pathExtension)")
            k += 1
        }
        let o = PHAssetResourceRequestOptions()
        o.isNetworkAccessAllowed = true  // originals kept only in iCloud are downloaded
        PHAssetResourceManager.default().writeData(for: r, toFile: url, options: o) { err in
            if let err = err { return self.fail(c, 500, "Photos couldn't export it: \(err.localizedDescription)") }
            self.json(c, ["path": url.path])
        }
    }
}

let PHOTOS_BRIDGE = PhotosBridge()

final class App: NSObject, NSApplicationDelegate, NSMenuDelegate, UNUserNotificationCenterDelegate {
    let item = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
    var running = false
    var jobs: [Job] = []
    var projects: [Project] = []
    var seen: [Int: String] = [:]
    var pendingOpen: [URL] = []
    var timer: Timer?

    func applicationDidFinishLaunching(_ n: Notification) {
        let menu = NSMenu()
        menu.delegate = self
        item.menu = menu
        UNUserNotificationCenter.current().delegate = self
        UNUserNotificationCenter.current().requestAuthorization(options: [.alert, .sound]) { _, _ in }
        if !UserDefaults.standard.bool(forKey: "didSetup") {
            installAgent()
            try? SMAppService.mainApp.register()
            UserDefaults.standard.set(true, forKey: "didSetup")
        }
        PHOTOS_BRIDGE.start()
        refresh()
        timer = Timer.scheduledTimer(withTimeInterval: 3, repeats: true) { [weak self] _ in self?.refresh() }
    }

    // Finder "Open With → VideoLab" or dropping videos on the app icon
    func application(_ app: NSApplication, open urls: [URL]) {
        let vids = urls.filter { VIDEO_EXT.contains($0.pathExtension.lowercased()) }
        if vids.isEmpty { return }
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.3) { self.startVideos(vids) }
    }

    // opening the app again (Applications, Spotlight) opens the upload page
    func applicationShouldHandleReopen(_ s: NSApplication, hasVisibleWindows: Bool) -> Bool {
        if running { openPage() } else { startServer() }
        return false
    }

    // MARK: background service

    func installAgent() {
        try? FileManager.default.createDirectory(at: PLIST.deletingLastPathComponent(), withIntermediateDirectories: true)
        let plist = """
        <?xml version="1.0" encoding="UTF-8"?>
        <!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
        <plist version="1.0"><dict>
          <key>Label</key><string>\(LABEL)</string>
          <key>ProgramArguments</key><array><string>\(VIDEOLAB)</string><string>ui</string><string>--no-browser</string></array>
          <key>WorkingDirectory</key><string>\(REPO.path)</string>
          <key>EnvironmentVariables</key><dict><key>PATH</key><string>/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin</string></dict>
          <key>RunAtLoad</key><true/>
          <key>KeepAlive</key><true/>
          <key>ProcessType</key><string>Interactive</string>
          <key>StandardOutPath</key><string>\(LOG.path)</string>
          <key>StandardErrorPath</key><string>\(LOG.path)</string>
        </dict></plist>
        """
        try? plist.write(to: PLIST, atomically: true, encoding: .utf8)
        run("/bin/launchctl", ["bootout", "gui/\(getuid())/\(LABEL)"])
        run("/bin/launchctl", ["bootstrap", "gui/\(getuid())", PLIST.path])
    }

    func startServer() {
        if FileManager.default.fileExists(atPath: PLIST.path) {
            run("/bin/launchctl", ["bootstrap", "gui/\(getuid())", PLIST.path])
        } else {
            installAgent()
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 2.5) { self.refresh(); if self.running { self.openPage() } }
    }

    // MARK: state

    func get<T: Decodable>(_ path: String, _ type: T.Type, _ done: @escaping (T?) -> Void) {
        var req = URLRequest(url: URL(string: BASE + path)!)
        req.timeoutInterval = 3
        URLSession.shared.dataTask(with: req) { data, _, _ in
            let v = data.flatMap { try? JSONDecoder().decode(T.self, from: $0) }
            DispatchQueue.main.async { done(v) }
        }.resume()
    }

    func refresh() {
        get("/api/jobs", [Job].self) { js in
            self.running = js != nil
            self.jobs = js ?? []
            self.checkFinished()
            self.updateIcon()
        }
        if projects.isEmpty { get("/api/projects", [Project].self) { self.projects = $0 ?? [] } }
    }

    func checkFinished() {
        for j in jobs {
            let before = seen[j.id]
            seen[j.id] = j.status
            guard let before = before, before != j.status else { continue }
            if j.status == "done" {
                notify("✅ \(j.label) is ready", "Edit, thumbnails and Shorts are in the output folder.", folder(j))
            } else if j.status == "failed" {
                notify("❌ \(j.label) failed", j.error ?? "Open VideoLab to see the log.", nil)
            }
        }
    }

    var current: Job? { jobs.first { $0.status == "running" } }
    var queued: Int { jobs.filter { $0.status == "queued" }.count }

    func updateIcon() {
        let busy = current != nil
        let img = NSImage(systemSymbolName: busy ? "film.fill" : "film", accessibilityDescription: "VideoLab")
        img?.isTemplate = true
        item.button?.image = img
        item.button?.imagePosition = .imageLeading
        item.button?.title = busy ? " Rendering" : ""
        item.button?.appearsDisabled = !running
    }

    func folder(_ j: Job) -> URL {
        let out = PROJECTS.appendingPathComponent(j.project).appendingPathComponent("output")
        return j.outputs.first.map { out.appendingPathComponent($0) } ?? out
    }

    func recentOutputs(_ n: Int) -> [(project: String, url: URL, date: Date)] {
        var all: [(String, URL, Date)] = []
        let fm = FileManager.default
        for p in (try? fm.contentsOfDirectory(atPath: PROJECTS.path)) ?? [] {
            let out = PROJECTS.appendingPathComponent(p).appendingPathComponent("output")
            for d in (try? fm.contentsOfDirectory(at: out, includingPropertiesForKeys: [.contentModificationDateKey])) ?? [] {
                guard (try? d.resourceValues(forKeys: [.isDirectoryKey]))?.isDirectory == true,
                      !d.lastPathComponent.hasPrefix(".") else { continue }
                let date = (try? d.resourceValues(forKeys: [.contentModificationDateKey]))?.contentModificationDate ?? .distantPast
                all.append((p, d, date))
            }
        }
        return Array(all.sorted { $0.2 > $1.2 }.prefix(n)).map { (project: $0.0, url: $0.1, date: $0.2) }
    }

    // MARK: menu

    func menuNeedsUpdate(_ menu: NSMenu) {
        menu.removeAllItems()
        var head = running ? "● VideoLab ready" : "○ VideoLab stopped"
        if let c = current {
            head = "⏳ Rendering: \(c.label)"
        }
        menu.addItem(disabled(head))
        if let c = current {
            let step = c.last.count > 70 ? String(c.last.prefix(70)) + "…" : c.last
            menu.addItem(disabled("     \(step.trimmingCharacters(in: .whitespaces))"))
        }
        if queued > 0 { menu.addItem(disabled("     \(queued) more waiting")) }
        menu.addItem(.separator())
        if running {
            menu.addItem(entry("Open VideoLab", #selector(openPage), "o"))
            menu.addItem(entry("New video…", #selector(newVideo), "n"))
            menu.addItem(entry("Library…", #selector(openFiles), "l"))
        } else {
            menu.addItem(entry("Start VideoLab", #selector(startClicked)))
        }
        menu.addItem(.separator())
        menu.addItem(disabled("Recent videos"))
        for r in recentOutputs(6) {
            let m = entry("   \(pretty(r.url.lastPathComponent))   · \(r.project)", #selector(openURL(_:)))
            m.representedObject = r.url
            menu.addItem(m)
        }
        let folders = NSMenuItem(title: "Open folder", action: nil, keyEquivalent: "")
        let sub = NSMenu()
        for p in ((try? FileManager.default.contentsOfDirectory(atPath: PROJECTS.path)) ?? []).sorted() where !p.hasPrefix(".") {
            let m = entry(p.uppercased() == "GTA6" ? "GTA6" : p.capitalized, #selector(openURL(_:)))
            m.representedObject = PROJECTS.appendingPathComponent(p)
            sub.addItem(m)
        }
        folders.submenu = sub
        menu.addItem(.separator())
        menu.addItem(folders)
        menu.addItem(.separator())
        if running { menu.addItem(entry("Stop VideoLab", #selector(stopServer))) }
        let login = entry("Start at login", #selector(toggleLogin))
        login.state = FileManager.default.fileExists(atPath: PLIST.path) ? .on : .off
        menu.addItem(login)
        menu.addItem(entry("Quit menu-bar icon", #selector(quit)))
    }

    func disabled(_ t: String) -> NSMenuItem {
        let m = NSMenuItem(title: t, action: nil, keyEquivalent: "")
        m.isEnabled = false
        return m
    }

    func entry(_ title: String, _ sel: Selector, _ key: String = "") -> NSMenuItem {
        let m = NSMenuItem(title: title, action: sel, keyEquivalent: key)
        m.target = self
        return m
    }

    // MARK: actions

    @objc func openPage() { NSWorkspace.shared.open(URL(string: BASE + "/")!) }
    @objc func openFiles() { NSWorkspace.shared.open(URL(string: BASE + "/#library")!) }
    @objc func openURL(_ s: NSMenuItem) { if let u = s.representedObject as? URL { NSWorkspace.shared.open(u) } }
    @objc func startClicked() { startServer() }
    @objc func quit() { NSApp.terminate(nil) }

    @objc func stopServer() {
        if current != nil {
            let a = NSAlert()
            a.messageText = "A video is still rendering"
            a.informativeText = "Stopping VideoLab cancels \"\(current!.label)\"."
            a.addButton(withTitle: "Keep rendering")
            a.addButton(withTitle: "Stop anyway")
            NSApp.activate(ignoringOtherApps: true)
            if a.runModal() == .alertFirstButtonReturn { return }
        }
        run("/bin/launchctl", ["bootout", "gui/\(getuid())/\(LABEL)"])
        DispatchQueue.main.asyncAfter(deadline: .now() + 1) { self.refresh() }
    }

    @objc func toggleLogin() {
        if FileManager.default.fileExists(atPath: PLIST.path) {
            try? FileManager.default.removeItem(at: PLIST)  // keeps running now; just not at next login
            try? SMAppService.mainApp.unregister()
        } else {
            installAgent()
            try? SMAppService.mainApp.register()
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 2) { self.refresh() }
    }

    @objc func newVideo() {
        let p = NSOpenPanel()
        p.allowsMultipleSelection = true
        p.canChooseDirectories = false
        p.allowedContentTypes = [.movie, .mpeg4Movie, .quickTimeMovie]
        p.allowsOtherFileTypes = true
        p.message = "Pick the video(s) to edit"
        NSApp.activate(ignoringOtherApps: true)
        if p.runModal() == .OK { startVideos(p.urls) }
    }

    func startVideos(_ urls: [URL]) {
        guard running else {
            pendingOpen = urls
            startServer()
            DispatchQueue.main.asyncAfter(deadline: .now() + 3) {
                if self.running, !self.pendingOpen.isEmpty { let u = self.pendingOpen; self.pendingOpen = []; self.startVideos(u) }
            }
            return
        }
        let videoProjects = projects.filter { $0.type != "story" && $0.type != "tech" }
        guard !videoProjects.isEmpty else { return }
        let a = NSAlert()
        a.messageText = urls.count == 1 ? "Edit \(urls[0].lastPathComponent)" : "Edit \(urls.count) videos"
        a.informativeText = "Which channel is this for?"
        let pop = NSPopUpButton(frame: NSRect(x: 0, y: 0, width: 260, height: 28))
        for p in videoProjects { pop.addItem(withTitle: "\(p.name)  ·  \(p.channel)") }
        if let last = UserDefaults.standard.string(forKey: "lastProject"),
           let i = videoProjects.firstIndex(where: { $0.name == last }) { pop.selectItem(at: i) }
        a.accessoryView = pop
        a.addButton(withTitle: "Start")
        a.addButton(withTitle: "Cancel")
        NSApp.activate(ignoringOtherApps: true)
        guard a.runModal() == .alertFirstButtonReturn else { return }
        let project = videoProjects[pop.indexOfSelectedItem].name
        UserDefaults.standard.set(project, forKey: "lastProject")
        submit(project: project, paths: urls.map(\.path))
    }

    func submit(project: String, paths: [String]) {
        let boundary = "vl-\(UUID().uuidString)"
        var body = Data()
        for (k, v) in [("project", project), ("disk_path", paths.joined(separator: "\n"))] {
            body.append("--\(boundary)\r\nContent-Disposition: form-data; name=\"\(k)\"\r\n\r\n\(v)\r\n".data(using: .utf8)!)
        }
        body.append("--\(boundary)--\r\n".data(using: .utf8)!)
        var req = URLRequest(url: URL(string: BASE + "/api/jobs")!)
        req.httpMethod = "POST"
        req.setValue("multipart/form-data; boundary=\(boundary)", forHTTPHeaderField: "Content-Type")
        req.httpBody = body
        URLSession.shared.dataTask(with: req) { data, resp, _ in
            let ok = (resp as? HTTPURLResponse)?.statusCode == 200
            let msg = data.flatMap { String(data: $0, encoding: .utf8) } ?? ""
            DispatchQueue.main.async {
                if ok {
                    self.notify("🎬 Started", "\(paths.count == 1 ? URL(fileURLWithPath: paths[0]).lastPathComponent : "\(paths.count) videos") → \(project). I'll tell you when it's done.", nil)
                    self.refresh()
                } else {
                    let a = NSAlert()
                    a.messageText = "Couldn't start the video"
                    a.informativeText = msg
                    a.runModal()
                }
            }
        }.resume()
    }

    // MARK: notifications

    func notify(_ title: String, _ body: String, _ open: URL?) {
        let c = UNMutableNotificationContent()
        c.title = title
        c.body = body
        c.sound = .default
        if let open = open { c.userInfo = ["open": open.path] }
        UNUserNotificationCenter.current().add(UNNotificationRequest(identifier: UUID().uuidString, content: c, trigger: nil))
    }

    func userNotificationCenter(_ c: UNUserNotificationCenter, didReceive r: UNNotificationResponse,
                                withCompletionHandler done: @escaping () -> Void) {
        if let p = r.notification.request.content.userInfo["open"] as? String {
            NSWorkspace.shared.open(URL(fileURLWithPath: p))
        }
        done()
    }

    func userNotificationCenter(_ c: UNUserNotificationCenter, willPresent n: UNNotification,
                                withCompletionHandler done: @escaping (UNNotificationPresentationOptions) -> Void) {
        done([.banner, .sound])
    }
}

let app = NSApplication.shared
let delegate = App()
app.delegate = delegate
app.setActivationPolicy(.accessory)
app.run()
