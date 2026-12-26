// Loki HUD - Translucent SwiftUI Floating Orb with menu bar tray
// Compiled via scripts/build_app.sh
// Compile: swiftc -O swift/LokiApp/main.swift -o bin/loki-hud \
//   -framework Cocoa -framework Foundation -framework SwiftUI

import Cocoa
import SwiftUI
import Foundation

// ── Protocol for typing the delegate ──────────────────────────────────────────

@objc protocol HUDAppDelegateProtocol: NSObjectProtocol {
    @objc optional func application(_ application: NSApplication,
                                    didFinishLaunchingWithOptions launchOptions: [NSObject: Any]?) -> Bool
    @objc optional func applicationWillTerminate(_ notification: Notification)
}

// ── AppDelegate class ────────────────────────────────────────────────────────

class AppDelegate: NSObject, HUDAppDelegateProtocol {
    // ---------------------------------------------------------------
    // MARK: - NSApplicationDelegate
    // ---------------------------------------------------------------

    func application(_ application: NSApplication,
                     didFinishLaunchingWithOptions launchOptions: [NSObject: Any]?) -> Bool {
        // --- Create socket directory and bind AF_UNIX SOCK_STREAM server ---
        print("SWIFT: applicationDidFinishLaunching called")
        let sockPath = NSHomeDirectory() + "/.loki/hud.sock"
        // Ensure parent directory exists (NSHomeDirectory() returns full path)
        let parentPath = (sockPath as NSString).deletingLastPathComponent
        if !FileManager.default.fileExists(atPath: parentPath) {
            try? FileManager.default.createDirectory(atPath: parentPath,
                                                     withIntermediateDirectories: true)
        }
        // Unlink stale socket so bind can succeed (throws; we ignore)
        try? FileManager.default.removeItem(atPath: sockPath)

        // Create AF_UNIX SOCK_STREAM socket
        let sd = socket(AF_UNIX, SOCK_STREAM, 0)
        if sd >= 0 {
            var sockAddress = sockaddr_un(sockPath)
            let sockAddressLen = sockAddress.len
            withUnsafePointer(to: &sockAddress) { ptr in
                let raw = UnsafeRawPointer(ptr).assumingMemoryBound(to: sockaddr.self)
                if Darwin.bind(sd, raw, sockAddressLen) == 0 {
                    if Darwin.listen(sd, 5) == 0 {
                        // Accept loop in background queue
                        DispatchQueue.global(qos: .userInitiated).async {
                            self.acceptLoop(sd)
                        }
                        // Log success to hud.log
                        let logMsg = "HUD server listening on \(sockPath)\n"
                        if let data = logMsg.data(using: .utf8) {
                            let logFilePath = NSHomeDirectory() + "/.loki/hud.log"
                            let fh = FileHandle(forWritingAtPath: logFilePath)
                            fh?.seekToEndOfFile()
                            fh?.write(data)
                            fh?.closeFile()
                        }
                        print(logMsg)
                    }
                }
            }
        } else {
            print("HUD socket create failed: \(String(cString: strerror(errno)))")
        }

        // Log startup
        let startupMsg = "Loki HUD application did finish launching\n"
        let startupLogPath = NSHomeDirectory() + "/.loki/hud.log"
        // Ensure the log file exists (FileHandle(forWritingAtPath:) returns nil if missing)
        FileManager.default.createFile(atPath: startupLogPath, contents: nil, attributes: nil)
        if let d = startupMsg.data(using: .utf8) {
            let fh = FileHandle(forWritingAtPath: startupLogPath)
            fh?.seekToEndOfFile()
            fh?.write(d)
            fh?.closeFile()
        }

        return true
    }

    func applicationWillTerminate(_ notification: Notification) {
        // Unlink stale socket on termination
        let sockPath = NSHomeDirectory() + "/.loki/hud.sock"
        try? FileManager.default.removeItem(atPath: sockPath)
    }

    // MARK: - Accept loop

    private func acceptLoop(_ sd: Int32) {
        while true {
            let clientfd = accept(sd, nil, nil)
            if clientfd < 0 { continue }

            // Read one NDJSON line from client
            let readBuf = UnsafeMutablePointer<CChar>.allocate(capacity: 4097)
            let bytesRead = read(clientfd, readBuf, 4096)
            if bytesRead > 0 {
                readBuf[bytesRead] = 0 // null-terminate
                if let text = String(cString: readBuf, encoding: .utf8) {
                    self.processIncoming(text)
                }
            }
            close(clientfd)
            readBuf.deallocate()
        }
    }

    private func processIncoming(_ text: String) {
        let trimmed = text.trimmingCharacters(in: .newlines)
        guard !trimmed.isEmpty else { return }

        // Parse NDJSON
        guard let data = trimmed.data(using: .utf8),
              let msg = try? JSONSerialization.jsonObject(with: data, options: []),
              let dict = msg as? [String: Any],
              let type = dict["type"] as? String else {
            // Log parse error
            let logPath = NSHomeDirectory() + "/.loki/hud.log"
            if let d = ("HUD parse error: cannot parse NDJSON: \(trimmed)\n").data(using: .utf8) {
                let fh = FileHandle(forWritingAtPath: logPath)
                fh?.seekToEndOfFile()
                fh?.write(d)
                fh?.closeFile()
            }
            return
        }

        // Dispatch to main queue for HUD UI updates
        DispatchQueue.main.async {
            // Print the event to console (visible in deploy script output)
            print("HUD event received: type=\(type) state=\(dict["state"] as? String ?? "idle") label=\(dict["label"] as? String ?? "")")
        }
    }
}

// ── sockaddr_un helper ─────────────────────────────────────────────────────

private struct sockaddr_un {
    var len: socklen_t
    var family: Int8
    var path: [Int8]

    init(_ path: String) {
        self.len = socklen_t(MemoryLayout<sockaddr_un>.size)
        self.family = Int8(AF_UNIX)
        // Pad to maximal path length
        let p = path.cString(using: .utf8)!.map { Int8($0) }
        // sockaddr_un path component is typically 108 chars on macOS
        let maxPath = 108
        self.path = p + [Int8](repeating: 0, count: maxPath - p.count)
    }
}