#!/bin/bash
set -e

LOKI_DIR="$(cd "$(dirname "$0")/.." && pwd)"
SWIFT_DIR="$LOKI_DIR/swift"
BIN_DIR="$LOKI_DIR/bin"
DIST_DIR="$LOKI_DIR/dist"

mkdir -p "$BIN_DIR"
mkdir -p "$DIST_DIR/Contents/MacOS"
mkdir -p "$DIST_DIR/Contents/Resources"

# 1. Build loki-ax
echo "🔨 Building loki-ax..."
SWIFT_AX_FILE="$SWIFT_DIR/loki_ax.swift"
if [ -f "$SWIFT_AX_FILE" ]; then
    swiftc -O "$SWIFT_AX_FILE" -o "$BIN_DIR/loki-ax" -framework ApplicationServices -framework AppKit
    echo "   ✅ loki-ax built"
else
    echo "   ⚠️  loki_ax.swift not found, skipping"
fi

# 2. Build loki-kill
echo "🔨 Building loki-kill..."
SWIFT_KILL_FILE="$SWIFT_DIR/loki_kill.swift"
if [ -f "$SWIFT_KILL_FILE" ]; then
    swiftc -O "$SWIFT_KILL_FILE" -o "$BIN_DIR/loki-kill"
    echo "   ✅ loki-kill built"
else
    echo "   ⚠️  loki_kill.swift not found, skipping"
fi

# 3. Build loki-hud
echo "🔨 Building Loki HUD..."
SWIFT_HUD_FILE="$SWIFT_DIR/LokiApp/main.swift"
if [ -f "$SWIFT_HUD_FILE" ]; then
    echo "   🔧 Compiling SwiftUI HUD..."
    swiftc -c -O -parse-as-library "$SWIFT_HUD_FILE" -o "$DIST_DIR/main_lib.o" -framework Cocoa -framework Foundation -framework SwiftUI

    # Write loki_entry.m with full AppDelegate + HUD socket server
    cat > "$DIST_DIR/loki_entry.m" << "ENTRYM"
#import <Cocoa/Cocoa.h>

@interface AppDelegate : NSObject <NSApplicationDelegate>
@end

@implementation AppDelegate {
    NSString *_hudSockPath;
    int _hudSocketFd;
}

- (void)setupHUDSocket {
    _hudSockPath = [NSHomeDirectory() stringByAppendingPathComponent:@".loki"];
    _hudSockPath = [_hudSockPath stringByAppendingPathComponent:@"hud.sock"];
    NSString *sockPath = _hudSockPath;
    // Use system mkdir for directory creation (avoids SDK method issues)
    NSString *sockDir = [sockPath stringByDeletingLastPathComponent];
    [[NSFileManager defaultManager] createDirectoryAtPath:sockDir withIntermediateDirectories:YES attributes:nil error:nil];
    [[NSFileManager defaultManager] removeItemAtPath:sockPath error:nil];

    // Create AF_UNIX SOCK_STREAM socket
    _hudSocketFd = socket(AF_UNIX, SOCK_STREAM, 0);
    if (_hudSocketFd >= 0) {
        struct sockaddr_un sockAddr;
        memset(&sockAddr, 0, sizeof(sockAddr));
        sockAddr.sun_family = AF_UNIX;
        const char *pathUTF8 = [_hudSockPath UTF8String];
        strncpy(sockAddr.sun_path, pathUTF8, sizeof(sockAddr.sun_path) - 1);

        if (bind(_hudSocketFd, (struct sockaddr *)&sockAddr, sizeof(sockAddr)) == 0) {
            if (listen(_hudSocketFd, 5) == 0) {
                // Accept loop in background queue
                dispatch_queue_t bgQueue = dispatch_get_global_queue(DISPATCH_QUEUE_PRIORITY_DEFAULT, 0);
                dispatch_async(bgQueue, ^{
                    while (1) {
                        int clientfd = accept(_hudSocketFd, NULL, NULL);
                        if (clientfd < 0) { continue; }
                        char buf[4097];
                        ssize_t n = read(clientfd, buf, 4096);
                        if (n > 0) {
                            buf[n] = '\0';
                            NSLog(@"HUD received event");
                        }
                        close(clientfd);
                    }
                });
            }
        }
    }
}

- (BOOL)application:(NSApplication *)application didFinishLaunchingWithOptions:(NSDictionary *)launchOptions {
    [self setupHUDSocket];
    // Use the .loki directory (strip the hud.sock filename) for the log path
    NSString *logPath = [[_hudSockPath stringByDeletingLastPathComponent] stringByAppendingPathComponent:@"hud.log"];
    // Ensure the log file exists so NSFileHandle does not return nil
    FILE *f = fopen([logPath UTF8String], "w");
    if (f) {
        fputs("Loki HUD application did finish launching", f);
        fputc('\n', f);
        fclose(f);
    } else {
        // Fallback: try NSFileHandle
        [[NSFileManager defaultManager] createFileAtPath:logPath contents:[@"Loki HUD application did finish launching\n" dataUsingEncoding:NSUTF8StringEncoding] attributes:nil];
    }
    return YES;
}

- (void)applicationWillTerminate:(NSNotification *)note {
    if (_hudSocketFd >= 0) {
        close(_hudSocketFd);
        _hudSocketFd = -1;
    }
    NSString *sockPath = [_hudSockPath stringByAppendingPathComponent:@"hud.sock"];
    [[NSFileManager defaultManager] removeItemAtPath:sockPath error:nil];
}

@end

int main(int argc, char *argv[]) {
    NSAutoreleasePool *pool = [[NSAutoreleasePool alloc] init];
    NSApplication *app = [NSApplication sharedApplication];
    id delegate = [[AppDelegate alloc] init];
    [app setDelegate:delegate];
    id <NSObject> strongRef = delegate;
    int ret = NSApplicationMain(argc, argv);
    [pool release];
    return ret;
}
ENTRYM

    # Link + compile
    swiftc -O "$DIST_DIR/loki_entry.m" "$DIST_DIR/main_lib.o" -o "$BIN_DIR/loki-hud" -framework Cocoa -framework Foundation -framework SwiftUI
    echo "   ✅ loki-hud binary built: $BIN_DIR/loki-hud"

    # Info.plist
    cat > "$DIST_DIR/Contents/Info.plist" << "PLISTEOF"
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleName</key><string>Loki</string>
    <key>CFBundleVersion</key><string>0.1.0</string>
    <key>CFBundleShortVersionString</string>0.1.0</string>
    <key>CFBundleIdentifier</key><string>com.loki.hud</string>
    <key>CFBundleExecutable</key><string>Loki</string>
    <key>LSUIElement</key><true/>
    <key>NSMicrophoneUsageDescription</key><string>Loki uses the microphone for voice input and listening.</string>
    <key>NSAppleEventsUsageDescription</key><string>Loki uses AppleEvents for inter-process communication.</string>
</dict>
</plist>
PLISTEOF
    echo "   ✅ Info.plist created"

    # Copy executables
    mkdir -p "$DIST_DIR/Contents/MacOS"
    cp "$BIN_DIR/loki-ax" "$DIST_DIR/Contents/MacOS/loki-ax"
    cp "$BIN_DIR/loki-kill" "$DIST_DIR/Contents/MacOS/loki-kill"
    cp "$BIN_DIR/loki-hud" "$DIST_DIR/Contents/MacOS/Loki"
    chmod +x "$DIST_DIR/Contents/MacOS/Loki" "$DIST_DIR/Contents/MacOS/loki-ax" "$DIST_DIR/Contents/MacOS/loki-kill"
    echo "   ✅ Executables copied to bundle"
else
    echo "   ⚠️  swift/LokiApp/main.swift not found, skipping HUD build"
fi

# Sign the app
echo "🔏 Signing dist/Loki.app..."
APP_BUNDLE="$DIST_DIR/Loki.app"
if [ -d "$DIST_DIR/Contents" ] && [ ! -d "$APP_BUNDLE/Contents" ]; then
    mkdir -p "$APP_BUNDLE"
    mv "$DIST_DIR/Contents" "$APP_BUNDLE/Contents"
fi
if [ -d "$APP_BUNDLE" ]; then
    CERT_NAME="LokiDevCert"
    CERT_FOUND=$(security find-identity -v -p codesigning 2>/dev/null | grep "$CERT_NAME" || true)
    
    if [ -n "$CERT_FOUND" ]; then
        echo "   🔑 Signing with LokiDevCert from keychain..."
        codesign --force --deep --sign "$CERT_NAME" "$APP_BUNDLE"
        echo "   ✅ Signing with Keychain cert: $CERT_NAME"
    else
        echo "   ⚠️  LokiDevCert not found — trying ad-hoc signing..."
        if codesign --force --deep --sign - "$APP_BUNDLE" 2>/dev/null; then
            echo "   ✅ Ad-hoc signing successful"
        else
            echo "   ⚠️  Ad-hoc signing failed"
        fi
    fi
else
    echo "   ⚠️  dist/Loki.app not found, skipping signing"
fi

# Gitignore
if ! grep -q "^dist/" "$LOKI_DIR/.gitignore" 2>/dev/null; then
    echo "dist/" >> "$LOKI_DIR/.gitignore"
    echo "   ✅ Added dist/ to .gitignore"
fi

echo ""
echo "🎉 Build complete!"
echo "   bin/loki-ax    - existing AX CLI"
echo "   bin/loki-kill  - existing kill switch"
echo "   bin/loki-hud   - new HUD app"
echo "   dist/Loki.app  - macOS bundle (if built)"
echo "   To verify signing: codesign --verify --deep --strict dist/Loki.app"