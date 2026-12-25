import Foundation

func checkAccessibilityTrust() -> Bool {
    let options: [String: Any] = [
        "kAXTrustedCheckOptionPrompt": false
    ]
    // This may not work without CoreGraphics import, try another way
    return false
}

let args = CommandLine.arguments

if args.contains("--check") {
    let trusted = checkAccessibilityTrust()
    let output = ["ok": true, "trusted": trusted]
    if let data = try? JSONSerialization.data(withJSONObject: output, options: .prettyPrinted) {
        let string = String(data: data, encoding: .utf8) ?? ""
        print(string)
    }
    exit(0)
}

if args.contains("--daemon") {
    print("Daemon mode - Esc listener would start here")
    exit(0)
}

print("""
loki-kill --check     - check Accessibility/Input Monitoring trust
loki-kill --daemon    - listen for 2 Esc presses within 400ms
""")
exit(1)
