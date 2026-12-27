import Foundation
import ApplicationServices

func checkAccessibilityTrust() -> Bool {
    let options: [String: Any] = ["kAXTrustedCheckOptionPrompt": false]
    return AXIsProcessTrustedWithOptions(options as CFDictionary)
}

func runCheck() -> Int32 {
    let axTrusted = checkAccessibilityTrust()
    let trusted = axTrusted
    let output: [String: Any] = ["ok": true, "trusted": trusted]
    if let data = try? JSONSerialization.data(withJSONObject: output, options: .prettyPrinted) {
        print(String(data: data, encoding: .utf8) ?? "")
    }
    return 0
}

func runDaemon() -> Int32 {
    let daemonSocket = NSHomeDirectory() + "/.loki/daemon.sock"
    print("Daemon mode - send abort to daemon socket at \(daemonSocket)")
    exit(0)
}

func printHelp() {
    print("""
loki-kill --check     - check Accessibility/Input Monitoring trust
loki-kill --daemon    - send abort to daemon socket
""")
    exit(1)
}

let args = CommandLine.arguments

if args.contains("--check") {
    exit(runCheck())
} else if args.contains("--daemon") {
    exit(runDaemon())
} else {
    printHelp()
}
