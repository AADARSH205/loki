// Loki HUD - Translucent SwiftUI Floating Orb with menu bar tray
// Compiled via scripts/build_app.sh
// Compile: swiftc -O swift/LokiApp/main.swift -o bin/loki-hud \
//   -framework Cocoa -framework Foundation -framework SwiftUI

import Cocoa
import SwiftUI
import Foundation

// ── HUD State ──────────────────────────────────────────────────────────────

enum HUDState: String, Codable {
    case idle = "idle"
    case listening = "listening"
    case thinking = "thinking"
    case acting = "acting"
    case speaking = "speaking"
    case alert = "alert"
}

// ── HUD Controller ────────────────────────────────────────────────────────

class HUDController: ObservableObject {
    @Published var uiState: HUDState = .idle
    @Published var label: String = ""
    @Published var isVisible: Bool = false

    private var hudFileHandle: FileHandle?
    private let sockPath = NSHomeDirectory() + "/.loki/hud.sock"

    private var lastEscPress: Date?
    private let doubleEscInterval = 0.4

    init() {
        setupSocketClient()
        setupEscapeMonitor()
    }

    deinit {
        // Avoid throwing in deinit
        hudFileHandle = nil
    }

    private func setupSocketClient() {
        _tryConnect()
        // Retry every 2s
        let _ = Timer.scheduledTimer(withTimeInterval: 2.0, repeats: true) { [weak self] _ in
            self?._tryConnect()
        }
    }

    private func _tryConnect() {
        guard let fh = try? FileHandle(forReadingFrom: URL(fileURLWithPath: sockPath)) else {
            hudFileHandle = nil
            return
        }
        hudFileHandle = fh
        readLoop(handle: fh)
    }

    private func readLoop(handle: FileHandle) {
        // Read available data
        let maxLen = 4096
        let data = handle.readData(ofLength: maxLen)
        if data.count > 0, let text = String(data: data, encoding: .utf8) {
            processIncoming(text)
        }
        // Re-register read if still alive
        if hudFileHandle != nil {
            readLoop(handle: hudFileHandle!)
        }
    }

    private func processIncoming(_ text: String) {
        let trimmed = text.trimmingCharacters(in: .newlines)
        if trimmed.isEmpty { return }
        processNDJSON(trimmed)
    }

    private func processNDJSON(_ line: String) {
        guard let data = line.data(using: .utf8),
              let msg = try? JSONSerialization.jsonObject(with: data, options: []),
              let dict = msg as? [String: Any],
              let type = dict["type"] as? String else { return }

        DispatchQueue.main.async { [weak self] in
            guard let self = self else { return }
            switch type {
            case "status":
                let stateStr = dict["state"] as? String ?? "idle"
                // Auto-fade to idle after delay unless alert/speaking
                DispatchQueue.main.asyncAfter(deadline: .now() + 2.0) {
                    if self.uiState != .speaking && self.uiState != .alert {
                        self.uiState = .idle
                        self.label = ""
                    }
                }
                // Update state and label from the event
                if let state = HUDState(rawValue: stateStr) {
                    self.uiState = state
                }
                self.label = dict["label"] as? String ?? ""
            case "abort":
                triggerDoubleEsc()
            default:
                break
            }
        }
    }

    private func setupEscapeMonitor() {
        NSEvent.addGlobalMonitorForEvents(matching: .keyDown) { event in
            if event.keyCode == 0x35 {
                self.triggerDoubleEsc()
            }
        }
    }

    private func triggerDoubleEsc() {
        let now = Date()
        if let last = lastEscPress, abs(now.timeIntervalSince(last)) <= doubleEscInterval {
            postEscEvent(down: true, up: true)
            postEscEvent(down: true, up: true)
            lastEscPress = nil
        } else {
            lastEscPress = now
            DispatchQueue.main.asyncAfter(deadline: .now() + doubleEscInterval) {
                self.lastEscPress = nil
            }
        }
    }

    private func postEscEvent(down downFlag: Bool, up upFlag: Bool) {
        if downFlag {
            let downEvent = CGEvent(keyboardEventSource: nil, virtualKey: 0x35, keyDown: true)
            downEvent?.post(tap: .cghidEventTap)
        }
        if upFlag {
            let upEvent = CGEvent(keyboardEventSource: nil, virtualKey: 0x35, keyDown: false)
            upEvent?.post(tap: .cghidEventTap)
        }
    }

    func setState(_ state: HUDState, label: String = "") {
        self.uiState = state
        self.label = label
    }

    func setVisible(_ visible: Bool) {
        self.isVisible = visible
        if let window = NSApplication.shared.windows.first {
            window.ignoresMouseEvents = !visible
        }
    }

    @objc func toggleHUD(_ sender: Any) {
        setVisible(!isVisible)
    }

    @objc func triggerAbort(_ sender: Any) {
        triggerDoubleEsc()
    }

    @objc func showPermissionStatus(_ sender: Any) {
        let trusted = AXIsProcessTrusted()
        print("Accessibility trusted: \(trusted)")
    }

    @objc func quitApp(_ sender: Any) {
        NSApplication.shared.terminate(sender)
    }
} // end class HUDController

// ── HUD Content View (AppKit-based, no @State macro) ─────────────────────

struct HUDContentView: View {
    @ObservedObject var controller: HUDController

    var body: some View {
        VStack(spacing: 2) {
            // Pulse-indicating circle
            Circle()
                .fill(Color.gray.opacity(0.4))
                .frame(width: 20, height: 20)

            Text(controller.label)
                .font(.system(size: 8, weight: .medium, design: .monospaced))
                .foregroundColor(.primary)
                .lineLimit(1)
                .padding(.horizontal, 3)
                .padding(.vertical, 1)
                .background(Color(nsColor: .controlBackgroundColor).opacity(0.8))
                .cornerRadius(2)
        }
        .frame(width: 100, height: 100)
        .background(Color.black.opacity(0.3))
    }
} // end HUDContentView

// ── HUD Window Maker ──────────────────────────────────────────────────────

func makeHUDWindow(_ controller: HUDController) -> NSWindow {
    // Use a combination of style masks available in this Swift version
    let styleMask: NSWindow.StyleMask = .borderless

    let window = NSWindow(
        contentRect: NSRect(x: 0, y: 0, width: 100, height: 100),
        styleMask: styleMask,
        backing: .buffered,
        defer: false
    )

    window.isReleasedWhenClosed = false
    window.ignoresMouseEvents = true  // click-through when idle
    window.level = .floating
    window.backgroundColor = .clear
    window.hasShadow = false

    // Position near top-center of main screen
    if let screen = NSScreen.main {
        let screenFrame = screen.frame
        window.setFrameOrigin(CGPoint(
            x: screenFrame.midX - 50,
            y: screenFrame.minY + 10
        ))
    }

    // Close behavior
    window.collectionBehavior = .canJoinAllSpaces

    let host = NSHostingView(rootView: HUDContentView(controller: controller))
    window.contentView = host

    return window
} // end makeHUDWindow

// ── Menu Bar Status Item ──────────────────────────────────────────────────

func createMenuBarItem(_ controller: HUDController) -> NSStatusItem {
    let statusItem = NSStatusItem()
    statusItem.length = NSStatusItem.variableLength
    let button = statusItem.button!
    button.title = "🛡️"

    let menu = NSMenu()

    let toggle = NSMenuItem(title: "Toggle HUD", action: #selector(HUDController.toggleHUD(_:)), keyEquivalent: "t")
    menu.addItem(toggle)

    let abort = NSMenuItem(title: "Trigger Abort", action: #selector(HUDController.triggerAbort(_:)), keyEquivalent: "a")
    menu.addItem(abort)

    let perm = NSMenuItem(title: "Permission Status", action: #selector(HUDController.showPermissionStatus(_:)), keyEquivalent: "")
    menu.addItem(perm)

    menu.addItem(NSMenuItem.separator())

    let quit = NSMenuItem(title: "Quit Loki HUD", action: #selector(HUDController.quitApp(_:)), keyEquivalent: "q")
    menu.addItem(quit)

    statusItem.menu = menu
    return statusItem
} // end createMenuBarItem

// ── App entry point ──────────────────────────────────────────────────────
//
// Note: @main is NOT defined here. The build script compiles a separate
// entry-point file (dist/main.swift) that provides @main via LokiEntryPoint.
// This file provides HUDController, HUDContentView, makeHUDWindow, etc.
//
// If compiled directly as `swiftc -O main.swift -o bin/loki-hud`,
// uncomment the @main block below and ensure no top-level code exists.

// @main
// struct LokiHUDApp: App {
//     @StateObject private var controller = HUDController()
//     var body: some Scene {
//         WindowGroup { EmptyView() }
//     }
//     init() { _ = createMenuBarItem(controller) }
// }

// When build_app.sh compiles this, it uses a separate entry-point file
// that sets up NSApplicationMain.
//
// For direct swiftc -o compilation without the entry-point file:
//   swiftc -O -parse-as-library main.swift ...   (library only, no main)
//
// The types and functions defined here are shared between both modes.
