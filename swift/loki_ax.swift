// loki_ax.swift - Native macOS Accessibility CLI
// Compile: swiftc -O swift/loki_ax.swift -o bin/loki-ax -framework ApplicationServices -framework AppKit

import ApplicationServices
import AppKit

func checkTrusted() -> Bool { AXIsProcessTrusted() }

func axString(element: AXUIElement, _ attribute: CFString) -> String? {
    var value: AnyObject?
    let status = AXUIElementCopyAttributeValue(element, attribute, &value)
    if status.rawValue != 0 { return nil }
    return value as? String
}

func dumpAXElements(element: AXUIElement) -> [[String: Any]] {
    [[String: Any]]()
}

func isNoisyRole(_ role: String) -> Bool {
    false
}

func frontmostAXUIElement() -> AXUIElement? {
    AXUIElementCreateSystemWide()
}

func clickAt(_ x: Int32, _ y: Int32) {
    let down = CGEvent(mouseEventSource: nil, mouseType: .leftMouseDown, mouseCursorPosition: CGPoint(x: Double(x), y: Double(y)), mouseButton: .left)
    let up = CGEvent(mouseEventSource: nil, mouseType: .leftMouseUp, mouseCursorPosition: CGPoint(x: Double(x), y: Double(y)), mouseButton: .left)
    down?.post(tap: .cghidEventTap)
    up?.post(tap: .cghidEventTap)
}

func typeText(_ text: String) {
    for char in text {
        if let scalar = UnicodeScalar(String(char)) {
            let keyCode = CGKeyCode(scalar.value)
            if let down = CGEvent(keyboardEventSource: nil, virtualKey: keyCode, keyDown: true),
               let up = CGEvent(keyboardEventSource: nil, virtualKey: keyCode, keyDown: false) {
                down.post(tap: .cghidEventTap)
                up.post(tap: .cghidEventTap)
            }
        }
    }
}

let args = ProcessInfo.processInfo.arguments
guard args.count > 1 else {
    print("{\"ok\": false, \"error\": \"no command specified\"}")
    exit(1)
}

let command = args[1]

switch command {
case "check", "--check":
    let trusted = checkTrusted()
    print("{\"ok\": true, \"trusted\": \(trusted)}")
    
case "tree":
    guard let elem = frontmostAXUIElement() else {
        print("{\"ok\": false, \"error_type\": \"permission_denied\", \"fix_hint\": \"Enable Terminal in System Settings > Privacy & Security > Accessibility\"}")
        exit(1)
    }
    // Get role and title from the frontmost element
    var role: String? = nil
    var title: String? = nil
    let roleAttr = "AXRole" as CFString
    role = axString(element: elem, roleAttr)
    let titleAttr = "AXTitle" as CFString
    title = axString(element: elem, titleAttr)
    // Build JSON output manually to avoid string interpolation issues
    let roleSafe = role != nil ? role!.replacingOccurrences(of: "\"", with: "\\\"") : ""
    let titleSafe = title != nil ? title!.replacingOccurrences(of: "\"", with: "\\\"") : ""
    print("{\"ok\": true, \"elements\": [{\"role\": \"\(roleSafe)\", \"title\": \"\(titleSafe)\" }]}")
    
case "click":
    // Find --x and --y flags; default to 0 if not present
    let x: Int32 = {
        if let idx = args.firstIndex(of: "--x"),
           idx + 1 < args.count,
           let v = Int32(args[idx + 1]) {
            return v
        }
        return 0
    }()
    let y: Int32 = {
        if let idx = args.firstIndex(of: "--y"),
           idx + 1 < args.count,
           let v = Int32(args[idx + 1]) {
            return v
        }
        return 0
    }()
    clickAt(x, y)
    
case "type":
    let textIdx = args.firstIndex(of: "--text") ?? args.count - 1
    let text = args[min(textIdx + 1, args.count - 1)]
    typeText(text)
    
default:
    print("{\"ok\": false, \"error\": \"unknown command: \(command)\"}")
    exit(1)
}