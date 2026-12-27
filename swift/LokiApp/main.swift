import Cocoa
import SwiftUI
import Darwin

// MARK: - NDJSON Events (sent via closure callback)

enum HUDEvent {
    case status(state: String, label: String)
    case reply(state: String, label: String, text: String)
    case approvalRequest(id: String, command: String, reason: String)
    case abort
    case stage(active: Bool, greeting: String)
    case audio_level(level: Double, speaking: Bool)
    case transcript(role: String, text: String)
    case widget(title: String, subtitle: String, rows: [[String: String]], media_url: String, media_title: String)
}

// MARK: - POSIX Unix Socket Server (~/.loki/hud.sock)

final class UnixSocketServer {
    private let socketPath: String
    private let logPath: String
    private let queue = DispatchQueue(label: "com.loki.hud.socket", qos: .utility)
    private let logLock = NSLock()
    private var serverFd: Int32 = -1
    private var running = false

    init() {
        let dir = NSHomeDirectory() + "/.loki"
        self.socketPath = dir + "/hud.sock"
        self.logPath = dir + "/hud.log"
    }

    func log(_ message: String) {
        logLock.lock()
        defer { logLock.unlock() }
        let dir = (logPath as NSString).deletingLastPathComponent
        try? FileManager.default.createDirectory(atPath: dir, withIntermediateDirectories: true)
        let line = message.hasSuffix("\n") ? message : (message + "\n")
        if !FileManager.default.fileExists(atPath: logPath) {
            FileManager.default.createFile(atPath: logPath, contents: Data(line.utf8))
            return
        }
        if let fh = FileHandle(forWritingAtPath: logPath) {
            defer { try? fh.close() }
            _ = try? fh.seekToEnd()
            fh.write(Data(line.utf8))
        }
    }

    func start(onEvent: @escaping (HUDEvent) -> Void) {
        let dir = (socketPath as NSString).deletingLastPathComponent
        try? FileManager.default.createDirectory(atPath: dir, withIntermediateDirectories: true)
        Darwin.unlink(socketPath)

        let fd = Darwin.socket(AF_UNIX, SOCK_STREAM, 0)
        guard fd >= 0 else {
            log("[LokiApp] ERROR: socket() failed: \(String(cString: strerror(errno)))")
            return
        }

        var addr = sockaddr_un()
        addr.sun_len = UInt8(MemoryLayout<sockaddr_un>.size)
        addr.sun_family = sa_family_t(AF_UNIX)
        let pathBytes = Array(socketPath.utf8CString)
        let maxLen = MemoryLayout<sockaddr_un>.size - 2
        guard pathBytes.count <= maxLen else {
            Darwin.close(fd)
            log("[LokiApp] ERROR: socket path too long")
            return
        }
        withUnsafeMutablePointer(to: &addr.sun_path) { ptr in
            ptr.withMemoryRebound(to: CChar.self, capacity: maxLen) { cPtr in
                for (i, b) in pathBytes.enumerated() { cPtr[i] = b }
            }
        }

        let addrLen = socklen_t(MemoryLayout<sockaddr_un>.size)
        withUnsafePointer(to: &addr) { ptr in
            ptr.withMemoryRebound(to: sockaddr.self, capacity: 1) { sockaddrPtr in
                Darwin.bind(fd, sockaddrPtr, addrLen)
            }
        }

        guard Darwin.listen(fd, 16) == 0 else {
            log("[LokiApp] ERROR: listen() failed: \(String(cString: strerror(errno)))")
            Darwin.close(fd)
            return
        }

        self.serverFd = fd
        self.running = true
        log("Loki HUD HUD server listening on \(socketPath)")

        queue.async { [weak self] in
            while let self, self.running {
                let clientFd = Darwin.accept(fd, nil, nil)
                if clientFd < 0 {
                    if !self.running { break }
                    continue
                }
                DispatchQueue.global(qos: .utility).async {
                    self.handleClient(clientFd, onEvent: onEvent)
                }
            }
        }
    }

    private func handleClient(_ clientFd: Int32, onEvent: @escaping (HUDEvent) -> Void) {
        defer { Darwin.close(clientFd) }
        var noSigPipe: Int32 = 1
        setsockopt(clientFd, SOL_SOCKET, SO_NOSIGPIPE, &noSigPipe, socklen_t(MemoryLayout<Int32>.size))

        var buffer = Data()
        var chunk = [UInt8](repeating: 0, count: 4096)

        while true {
            let n = Darwin.read(clientFd, &chunk, chunk.count)
            if n <= 0 { break }
            buffer.append(chunk, count: n)

            while let nlIndex = buffer.firstIndex(of: 0x0A) {
                let lineData = buffer.subdata(in: buffer.startIndex..<nlIndex)
                buffer.removeSubrange(buffer.startIndex...nlIndex)
                processLine(lineData, onEvent: onEvent)
            }
        }
        if !buffer.isEmpty {
            processLine(buffer, onEvent: onEvent)
        }
    }

    private func processLine(_ data: Data, onEvent: @escaping (HUDEvent) -> Void) {
        guard let raw = String(data: data, encoding: .utf8)?
            .trimmingCharacters(in: .whitespacesAndNewlines),
              !raw.isEmpty else { return }

        log(raw)

        guard let jsonData = raw.data(using: .utf8),
              let obj = try? JSONSerialization.jsonObject(with: jsonData) as? [String: Any],
              let type = obj["type"] as? String else { return }

        switch type {
        case "status":
            let state = (obj["state"] as? String) ?? "acting"
            let label = (obj["label"] as? String) ?? ""
            onEvent(.status(state: state, label: label))
        case "reply":
            let state = (obj["state"] as? String) ?? "done"
            let label = (obj["label"] as? String) ?? "Loki"
            let text = (obj["text"] as? String) ?? ""
            onEvent(.reply(state: state, label: label, text: text))
        case "approval_request":
            let id = (obj["id"] as? String) ?? UUID().uuidString
            let command = (obj["command"] as? String) ?? ""
            let reason = (obj["reason"] as? String) ?? "Action requires confirmation"
            onEvent(.approvalRequest(id: id, command: command, reason: reason))
        case "abort":
            onEvent(.abort)
        default:
            break
        }
    }

    func stop() {
        running = false
        if serverFd >= 0 {
            Darwin.close(serverFd)
            serverFd = -1
        }
        Darwin.unlink(socketPath)
    }
}

// MARK: - Daemon Client

func sendToDaemon(_ payload: [String: Any]) {
    guard var data = try? JSONSerialization.data(withJSONObject: payload, options: []) else {
        return
    }
    data.append(0x0A)
    let daemonSock = NSHomeDirectory() + "/.loki/loki.sock"

    DispatchQueue.global().async {
        let fd = Darwin.socket(AF_UNIX, SOCK_STREAM, 0)
        guard fd >= 0 else { return }
        defer { Darwin.close(fd) }

        var noSigPipe: Int32 = 1
        setsockopt(fd, SOL_SOCKET, SO_NOSIGPIPE, &noSigPipe, socklen_t(MemoryLayout<Int32>.size))
        var tv = timeval(tv_sec: 0, tv_usec: 300_000)
        setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &tv, socklen_t(MemoryLayout<timeval>.size))
        setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, socklen_t(MemoryLayout<timeval>.size))

        var addr = sockaddr_un()
        addr.sun_len = UInt8(MemoryLayout<sockaddr_un>.size)
        addr.sun_family = sa_family_t(AF_UNIX)
        let bytes = Array(daemonSock.utf8CString)
        let maxLen = MemoryLayout<sockaddr_un>.size - 2
        guard bytes.count <= maxLen else { return }
        withUnsafeMutablePointer(to: &addr.sun_path) { ptr in
            ptr.withMemoryRebound(to: CChar.self, capacity: maxLen) { cPtr in
                for (i, b) in bytes.enumerated() { cPtr[i] = b }
            }
        }

        let addrLen = socklen_t(MemoryLayout<sockaddr_un>.size)
        withUnsafePointer(to: &addr) { ptr in
            ptr.withMemoryRebound(to: sockaddr.self, capacity: 1) { sockaddrPtr in
                Darwin.connect(fd, sockaddrPtr, addrLen)
            }
        }
        guard data.count > 0 else { return }

        data.withUnsafeBytes { rawBuf in
            guard let base = rawBuf.baseAddress else { return }
            var written = 0
            while written < data.count {
                let n = Darwin.write(fd, base.advanced(by: written), data.count - written)
                if n <= 0 { break }
                written += n
            }
        }
    }
}

// MARK: - HUD State

@objc(HUDState) class HUDState: NSObject, ObservableObject {
    @objc dynamic var mode: String = "hidden"
    @objc dynamic var statusState: String = "idle"
    @objc dynamic var label: String = "Loki"
    @objc dynamic var replyText: String = ""
    @objc dynamic var approvalId: String = ""
    @objc dynamic var approvalCommand: String = ""
    @objc dynamic var approvalReason: String = ""
    @objc dynamic var promptInput: String = ""
    @objc dynamic var isHovered: Bool = false
    @objc dynamic var isPinned: Bool = false
    @objc dynamic var copiedFeedback: Bool = false
    @objc dynamic var focusTrigger: Int = 0

    var dotColor: NSColor {
        switch statusState {
        case "listening": return .blue
        case "thinking":  return .orange
        case "acting":    return .cyan
        case "done":      return .green
        case "error":     return .red
        default:          return .gray
        }
    }
}

// MARK: - Visual Effect Blur

struct VisualEffectBlur: NSViewRepresentable {
    func makeNSView(context: Context) -> NSVisualEffectView {
        let view = NSVisualEffectView()
        view.material = .hudWindow
        view.blendingMode = .behindWindow
        view.state = .active
        return view
    }
    func updateNSView(_ nsView: NSVisualEffectView, context: Context) {}
}

// MARK: - Capsule View

struct CapsuleView: View {
    @ObservedObject var state: HUDState
    let onSubmitPrompt: () -> Void
    let onDismiss: () -> Void
    let onAbort: () -> Void
    let onApprove: (String, Bool) -> Void

    @FocusState private var isInputFocused: Bool

    var body: some View {
        ZStack {
            VisualEffectBlur()
                .overlay(Color.black.opacity(0.45))

            content
                .padding(.horizontal, 14)
                .padding(.vertical, 10)
        }
        .clipShape(RoundedRectangle(cornerRadius: 18, style: .continuous))
        .overlay(
            RoundedRectangle(cornerRadius: 18, style: .continuous)
                .stroke(Color.white.opacity(0.16), lineWidth: 1)
        )
        .onHover { hovering in
            state.isHovered = hovering
        }
    }

    @ViewBuilder
    private var content: some View {
        switch state.mode {
        case "hidden":
            EmptyView()

        case "status":
            HStack(spacing: 10) {
                Circle()
                    .fill(Color(state.dotColor))
                    .frame(width: 9, height: 9)
                    .shadow(color: Color(state.dotColor).opacity(0.8), radius: 4)
                Text(state.label.isEmpty ? state.statusState.capitalized : state.label)
                    .font(.system(size: 13, weight: .medium))
                    .foregroundColor(.white)
                    .lineLimit(1)
                    .truncationMode(.tail)
                Spacer(minLength: 6)
                Button("Stop", action: onAbort)
                    .buttonStyle(.plain)
                    .font(.system(size: 11, weight: .semibold))
                    .foregroundColor(.white)
                    .padding(.horizontal, 9)
                    .padding(.vertical, 4)
                    .background(Color.red.opacity(0.75))
                    .clipShape(Capsule())
            }

        case "quickType":
            HStack(spacing: 10) {
                Image("bolt.fill")
                    .foregroundColor(.cyan)
                    .font(.system(size: 13))
                TextField("Ask Loki anything...", text: $state.promptInput)
                    .textFieldStyle(.plain)
                    .font(.system(size: 14))
                    .foregroundColor(.white)
                    .focused($isInputFocused)
                    .onSubmit(onSubmitPrompt)
                Button("Run", action: onSubmitPrompt)
                    .buttonStyle(.plain)
                    .font(.system(size: 11, weight: .semibold))
                    .foregroundColor(.black)
                    .padding(.horizontal, 10)
                    .padding(.vertical, 5)
                    .background(Color.cyan)
                    .clipShape(Capsule())
                Button(action: onDismiss) {
                    Image("xmark")
                        .font(.system(size: 11, weight: .bold))
                        .foregroundColor(.white.opacity(0.7))
                }
                .buttonStyle(.plain)
            }

        case "reply":
            VStack(alignment: .leading, spacing: 8) {
                HStack(spacing: 8) {
                    Circle()
                        .fill(Color.red)
                        .frame(width: 8, height: 8)
                    Text(state.label)
                        .font(.system(size: 13, weight: .semibold))
                        .foregroundColor(.white)
                        .lineLimit(1)
                    Spacer()
                    Button(state.copiedFeedback ? "Copied" : "Copy") {
                        NSPasteboard.general.clearContents()
                        NSPasteboard.general.setString(state.replyText, forType: .string)
                        state.copiedFeedback = true
                    }
                    .buttonStyle(.plain)
                    .font(.system(size: 11, weight: .medium))
                    .foregroundColor(.white.opacity(0.85))
                    .padding(.horizontal, 8)
                    .padding(.vertical, 3)
                    .background(Color.white.opacity(0.14))
                    .clipShape(Capsule())

                    Button(action: { state.isPinned.toggle() }) {
                        Image(state.isPinned ? "pin.fill" : "pin")
                            .font(.system(size: 11))
                            .foregroundColor(state.isPinned ? .cyan : .white.opacity(0.7))
                    }
                    .buttonStyle(.plain)

                    Button(action: onDismiss) {
                        Image("xmark")
                            .font(.system(size: 11, weight: .bold))
                            .foregroundColor(.white.opacity(0.7))
                    }
                    .buttonStyle(.plain)
                }

                ScrollView {
                    Text(state.replyText)
                        .font(.system(size: 12.5))
                        .foregroundColor(.white.opacity(0.92))
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .textSelection(.enabled)
                }
                .frame(maxHeight: 150)
            }

        case "approval":
            VStack(alignment: .leading, spacing: 8) {
                HStack(spacing: 8) {
                    Image("exclamationmark.triangle.fill")
                        .foregroundColor(.yellow)
                        .font(.system(size: 13))
                    Text("Approval Required")
                        .font(.system(size: 13, weight: .semibold))
                        .foregroundColor(.white)
                    Spacer()
                    Text(state.approvalReason)
                        .font(.system(size: 11))
                        .foregroundColor(.white.opacity(0.7))
                        .lineLimit(1)
                }

                Text(state.approvalCommand)
                    .font(.system(size: 12, design: .monospaced))
                    .foregroundColor(.cyan)
                    .lineLimit(3)
                    .padding(8)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .background(Color.black.opacity(0.45))
                    .clipShape(RoundedRectangle(cornerRadius: 8))

                HStack {
                    Spacer()
                    Button("Deny (Esc)") {
                        onApprove(state.approvalId, false)
                    }
                    .buttonStyle(.plain)
                    .font(.system(size: 12, weight: .semibold))
                    .foregroundColor(.white)
                    .padding(.horizontal, 12)
                    .padding(.vertical, 5)
                    .background(Color.red.opacity(0.8))
                    .clipShape(Capsule())

                    Button("Approve (Return)") {
                        onApprove(state.approvalId, true)
                    }
                    .buttonStyle(.plain)
                    .font(.system(size: 12, weight: .semibold))
                    .foregroundColor(.black)
                    .padding(.horizontal, 12)
                    .padding(.vertical, 5)
                    .background(Color.green)
                    .clipShape(Capsule())
                }
            }
        default:
            EmptyView()
        }
    }
}

// MARK: - Floating Capsule Panel

class CapsulePanel: NSPanel {
    var allowKeyFocus: Bool = false
    override var canBecomeKey: Bool { allowKeyFocus }
    override var canBecomeMain: Bool { false }
}

// MARK: - AppDelegate

@objc(AppDelegate) class AppDelegate: NSObject, NSApplicationDelegate {
    let state = HUDState()
    let socketServer = UnixSocketServer()
    var panel: CapsulePanel?
    var statusItem: NSStatusItem?
    var autoHideTimer: Timer?

    // Hotkey tracking
    private var pttTimer: Timer?
    private var pttActive = false
    private var optCmdDown = false

    func applicationDidFinishLaunching(_ notification: Notification) {
        setupPanel()
        setupMenuBar()
        socketServer.start { [weak self] event in
            self?.handleHUDEvent(event)
        }
    }

    func applicationWillTerminate(_ notification: Notification) {
        socketServer.stop()
    }

    private func setupPanel() {
        let p = CapsulePanel(contentRect: NSRect(x: 0, y: 0, width: 340, height: 48),
                            styleMask: [.borderless, .nonactivatingPanel],
                            backing: .buffered, defer: false)
        p.isOpaque = false
        p.backgroundColor = .clear
        p.hasShadow = true
        p.level = .statusBar
        p.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .ignoresCycle]
        p.hidesOnDeactivate = false
        p.isMovableByWindowBackground = true

        let view = CapsuleView(state: state,
                               onSubmitPrompt: { [weak self] in self?.submitQuickPrompt() },
                               onDismiss: { [weak self] in self?.hidePanel() },
                               onAbort: { [weak self] in self?.triggerAbort() },
                               onApprove: { [weak self] id, approved in self?.respondApproval(id: id, approved: approved) })
        p.contentView = NSHostingView(rootView: view)
        self.panel = p
    }

    private func showPanel(size: NSSize, focus: Bool) {
        let screen = NSScreen.main ?? NSScreen.screens.first
        let visible = screen?.visibleFrame ?? NSRect(x: 0, y: 0, width: 1280, height: 800)
        let originX = visible.midX - (size.width / 2.0)
        let originY = visible.maxY - size.height - 8.0
        panel?.allowKeyFocus = focus
        panel?.setFrame(NSRect(x: originX, y: originY, width: size.width, height: size.height),
                        display: true, animate: true)
        if focus {
            NSApp.activate(ignoringOtherApps: true)
            panel?.makeKeyAndOrderFront(nil)
        } else {
            panel?.orderFrontRegardless()
        }
    }

    private func hidePanel() {
        autoHideTimer?.invalidate()
        autoHideTimer = nil
        panel?.allowKeyFocus = false
        panel?.orderOut(nil)
    }

    private func scheduleAutoHide(seconds: TimeInterval = 8.0) {
        autoHideTimer = Timer.scheduledTimer(withTimeInterval: seconds, repeats: false) { [weak self] _ in
            Task { @MainActor [weak self] in
                guard let self else { return }
                if self.state.isHovered || self.state.isPinned ||
                   self.state.mode == "quickType" || self.state.mode == "approval" {
                    return
                }
                self.hidePanel()
            }
        }
    }

    private func handleHUDEvent(_ event: HUDEvent) {
        DispatchQueue.main.async {
            switch event {
            case let .status(statusState, label):
                self.state.statusState = statusState
                self.state.label = label
                if statusState == "idle" && self.state.label.isEmpty {
                    self.hidePanel()
                    return
                }
                self.state.mode = "status"
                self.showPanel(size: NSSize(width: 340, height: 48), focus: false)
                if statusState == "done" || statusState == "error" || statusState == "idle" {
                    self.scheduleAutoHide(seconds: 6.0)
                }

            case let .reply(statusState, label, text):
                self.state.statusState = statusState
                self.state.label = label
                self.state.replyText = text
                self.state.copiedFeedback = false
                self.state.mode = "reply"
                self.showPanel(size: NSSize(width: 480, height: 210), focus: false)
                self.scheduleAutoHide(seconds: 8.0)

            case let .approvalRequest(id, command, reason):
                self.state.approvalId = id
                self.state.approvalCommand = command
                self.state.approvalReason = reason
                self.state.mode = "approval"
                self.showPanel(size: NSSize(width: 480, height: 152), focus: true)

            case .abort:
                self.state.statusState = "error"
                self.state.label = "Aborted"
                self.state.mode = "status"
                self.showPanel(size: NSSize(width: 260, height: 48), focus: false)
                self.scheduleAutoHide(seconds: 2.0)
            }
        }
    }

    private func openQuickType() {
        if state.mode == "quickType" && panel?.isVisible == true {
            hidePanel()
            return
        }
        autoHideTimer?.invalidate()
        state.promptInput = ""
        state.mode = "quickType"
        showPanel(size: NSSize(width: 460, height: 58), focus: true)
    }

    private func submitQuickPrompt() {
        let prompt = state.promptInput.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !prompt.isEmpty else {
            hidePanel()
            return
        }
        state.promptInput = ""
        state.statusState = "thinking"
        state.label = "Thinking..."
        state.mode = "status"
        showPanel(size: NSSize(width: 340, height: 48), focus: false)
        sendToDaemon(["type": "run_task", "prompt": prompt, "source": "hud"])
    }

    private func respondApproval(id: String, approved: Bool) {
        sendToDaemon(["type": "approval_response", "id": id, "approved": approved])
        state.statusState = approved ? "acting" : "error"
        state.label = approved ? "Approved" : "Denied"
        state.mode = "status"
        showPanel(size: NSSize(width: 280, height: 48), focus: false)
        scheduleAutoHide(seconds: 3.0)
    }

    private func triggerAbort() {
        sendToDaemon(["type": "abort"])
        handleHUDEvent(.abort)
    }

    private func setupMenuBar() {
        statusItem = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
        if let button = statusItem?.button {
            if let img = NSImage(systemSymbolName: "bolt.fill", accessibilityDescription: "Loki") {
                img.isTemplate = true
                button.image = img
            } else {
                button.title = "L"
            }
        }

        let menu = NSMenu()
        let ask = NSMenuItem(title: "Quick Ask (Opt+Space)", action: #selector(menuQuickAsk), keyEquivalent: "")
        ask.target = self
        menu.addItem(ask)

        let toggle = NSMenuItem(title: "Toggle Capsule", action: #selector(menuToggleHUD), keyEquivalent: "")
        toggle.target = self
        menu.addItem(toggle)

        let abort = NSMenuItem(title: "Abort Task", action: #selector(menuAbortTask), keyEquivalent: "")
        abort.target = self
        menu.addItem(abort)

        menu.addItem(.separator())

        let quit = NSMenuItem(title: "Quit", action: #selector(menuQuit), keyEquivalent: "q")
        quit.target = self
        menu.addItem(quit)

        statusItem?.menu = menu
    }

    @objc private func menuQuickAsk() { openQuickType() }
    @objc private func menuToggleHUD() {
        if panel?.isVisible == true {
            hidePanel()
        } else {
            state.statusState = "done"
            state.label = "Loki Ready"
            state.mode = "status"
            showPanel(size: NSSize(width: 280, height: 48), focus: false)
        }
    }
    @objc private func menuAbortTask() { triggerAbort() }
    @objc private func menuQuit() { NSApp.terminate(nil) }

    // MARK: Hotkey handling - simplified to avoid Swift 6 Sendable issues

    private func processHotkeyEvent(_ event: NSEvent) {
        if event.type == .keyDown {
            if event.keyCode == 49 && (event.modifierFlags.rawValue & 1 << 1) != 0 {
                openQuickType()
            }
            return
        }
        if event.type == .flagsChanged {
            let isOptCmd = (event.modifierFlags.rawValue & 1 << 1) != 0 &&
                          (event.modifierFlags.rawValue & 1 << 13) != 0
            if isOptCmd {

            }
        }
    }
}

// MARK: - Top-Level Entry Point (No @main, No main.m)

let app = NSApplication.shared
let delegate = AppDelegate()
app.delegate = delegate
app.setActivationPolicy(.accessory)
withExtendedLifetime(delegate) {
    app.run()
}
