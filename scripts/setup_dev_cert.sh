#!/bin/bash
# Setup dev code-signing identity "LokiDevCert" for macOS.
# Ensures LokiDevCert is a valid, trusted code-signing identity that appears
# in `security find-identity -v -p codesigning` as "1 valid identities found".
# Idempotent: exits 0 if already valid; cleans up broken entries before regenerating.
set -euo pipefail

OPENSSL="/usr/bin/openssl"
# Resolve login keychain path reliably (works even in non-interactive contexts)
LOGIN_KEYCHAIN="/Users/$USER/Library/Keychains/login.keychain-db"
CERT_NAME="LokiDevCert"
CERT_CNF="/tmp/loki_cert.cnf"
TMP_P12="/tmp/loki_dev_cert.p12"
TMP_PASS="LokiCert2026"
KEYCHAIN_KEY_PATH="$HOME/.loki/dev_cert.key"
CERT_PATH="$HOME/.loki/dev_cert.pem"

# ── Helper: exit cleanup ──
cleanup() {
    rm -f "$TMP_P12" "$CERT_CNF"
}
trap cleanup EXIT

# ── 1. Idempotent check: if already valid, exit 0 ──
CERT_FOUND=$(security find-identity -v -p codesigning 2>/dev/null | grep -F "$CERT_NAME" || true)
if [ -n "$CERT_FOUND" ]; then
    echo "✅ Identity '$CERT_NAME' already exists and is valid in keychain."
    exit 0
fi

# ── 2. Clean up any broken/duplicate LokiDevCert entries ──
echo "🔧 Cleaning up any broken/duplicate LokiDevCert entries..."
"$OPENSSL" pkcs12 -delete -clcerts -nocerts -nokeys -inkey "$KEYCHAIN_KEY_PATH" -passin "pass:$TMP_PASS" 2>/dev/null || true
security delete-certificate -c "$CERT_NAME" "$LOGIN_KEYCHAIN" 2>/dev/null || true

# ── 3. Generate self-signed cert + private key with proper Code Signing extensions ──
echo "🔐 Generating self-signed Code Signing cert + key via $OPENSSL..."

# Write a temp OpenSSL config with proper v3_codeSign extensions (no -extcode flag; LibreSSL/macOS compatible)
cat > "$CERT_CNF" << 'EOF'
[req]
distinguished_name = dn
x509_extensions = v3_codesign
prompt = no
[dn]
CN = LokiDevCert
[v3_codesign]
basicConstraints = critical,CA:FALSE
keyUsage = critical,digitalSignature
extendedKeyUsage = codeSigning
EOF

# Generate RSA 2048 private key (chmod 600 later)
"$OPENSSL" genrsa -out "$KEYCHAIN_KEY_PATH" 2048 2>/dev/null
chmod 600 "$KEYCHAIN_KEY_PATH"
echo "   ✅ Private key: $KEYCHAIN_KEY_PATH"

# Generate self-signed X.509 cert using the config (no -extcode flag; LibreSSL/macOS compatible)
"$OPENSSL" req -new -x509 -key "$KEYCHAIN_KEY_PATH" \
    -out "$CERT_PATH" \
    -subj "/CN=LokiDevCert" \
    -nodes \
    -set_serial 01 \
    -days 3650 \
    -config "$CERT_CNF" \
    -extensions v3_codesign
echo "   ✅ Certificate: $CERT_PATH"

# ── 4. Bundle cert + key into PKCS#12 and import into login keychain ──
echo "📦 Bundling into PKCS#12 and importing into login keychain..."
"$OPENSSL" pkcs12 -export \
    -out "$TMP_P12" \
    -inkey "$KEYCHAIN_KEY_PATH" \
    -in "$CERT_PATH" \
    -passout "pass:$TMP_PASS" 2>/dev/null

# Import the .p12 into the login keychain, trusting codesign
security import "$TMP_P12" -k "$LOGIN_KEYCHAIN" -P "$TMP_PASS" \
    -T /usr/bin/codesign -T /usr/bin/security 2>/dev/null || true

# Shred the temp .p12 file
shred -u "$TMP_P12" 2>/dev/null || rm -f "$TMP_P12"

# ── 5. Set User Code Signing Trust automatically ──
echo "🔏 Setting Code Signing trust for $CERT_NAME..."
# This triggers a single macOS Touch ID / password prompt (no sudo required)
security add-trusted-cert -r trustRoot -p codeSign -k "$LOGIN_KEYCHAIN" "$CERT_PATH" 2>/dev/null || {
    # If non-interactive and failed, print the exact manual command
    echo "⚠️  add-trusted-cert failed (likely non-interactive session)."
    echo "   Run this manually to trust the cert:"
    echo "      security add-trusted-cert -r trustRoot -p codeSign -k \"$LOGIN_KEYCHAIN\" $CERT_PATH"
}

# Refresh keychain trust
security sync-keychain -l "$LOGIN_KEYCHAIN" 2>/dev/null || true

# ── 6. Verify before exiting ──
echo "🔍 Verifying LokiDevCert identity..."
CERT_AFTER=$(security find-identity -v -p codesigning 2>/dev/null | grep -F "$CERT_NAME" || true)

if echo "$CERT_AFTER" | grep -q "LokiDevCert"; then
    echo "✅ LokiDevCert is now a valid, trusted code-signing identity."
    echo "   Verified via: security find-identity -v -p codesigning"
    exit 0
else
    echo "⚠️  LokiDevCert was imported but not found in code-signing identities."
    echo "   This may require a re-login/reboot for Keychain sync, or manual trust setup."
    echo "   Try: security find-identity -v -p codesigning | grep LokiDevCert"
    exit 1
fi