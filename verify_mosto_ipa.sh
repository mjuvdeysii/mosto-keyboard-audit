#!/usr/bin/env bash
# Mosto键盘 (Mosto Keyboard) — Public Standalone Binary Privacy & Zero-Network Verifier
# License: MIT
#
# Verifies any compiled MossOttoKeyboard.ipa, MossOttoKeyboard.app, or MossOttoKeyboardExt.appex
# using standard macOS Apple Developer tools (otool, nm, codesign, shasum, grep) with zero source access required.
#
# Usage:
#   bash verify_mosto_ipa.sh /path/to/MossOttoKeyboard.ipa
#   bash verify_mosto_ipa.sh /path/to/MossOttoKeyboard.app

set -euo pipefail

if [[ $# -lt 1 ]]; then
  echo "Usage: bash $0 <path-to-MossOttoKeyboard.ipa | MossOttoKeyboard.app | MossOttoKeyboardExt.appex>"
  exit 1
fi

INPUT_PATH="$1"
TMP_EXTRACT=""
cleanup() {
  if [[ -n "$TMP_EXTRACT" && -d "$TMP_EXTRACT" ]]; then
    rm -rf "$TMP_EXTRACT"
  fi
}
trap cleanup EXIT

APP_DIR=""
APPEX_DIR=""

if [[ "$INPUT_PATH" == *.ipa && -f "$INPUT_PATH" ]]; then
  TMP_EXTRACT="$(mktemp -d)"
  unzip -q "$INPUT_PATH" -d "$TMP_EXTRACT"
  APP_DIR="$(find "$TMP_EXTRACT/Payload" -maxdepth 1 -name "*.app" | head -n 1)"
  APPEX_DIR="$APP_DIR/PlugIns/MossOttoKeyboardExt.appex"
elif [[ "$INPUT_PATH" == *.app && -d "$INPUT_PATH" ]]; then
  APP_DIR="$INPUT_PATH"
  APPEX_DIR="$APP_DIR/PlugIns/MossOttoKeyboardExt.appex"
elif [[ "$INPUT_PATH" == *.appex && -d "$INPUT_PATH" ]]; then
  APPEX_DIR="$INPUT_PATH"
else
  echo "ERROR: Could not open .ipa, .app, or .appex at: $INPUT_PATH"
  exit 1
fi

if [[ ! -d "$APPEX_DIR" || ! -f "$APPEX_DIR/MossOttoKeyboardExt" ]]; then
  echo "ERROR: Missing keyboard extension executable at $APPEX_DIR/MossOttoKeyboardExt"
  exit 1
fi

APPEX_BIN="$APPEX_DIR/MossOttoKeyboardExt"
FAILURES=0
pass() { printf "PASS  %s\n" "$1"; }
fail() { printf "FAIL  %s -> %s\n" "$1" "$2"; FAILURES=$((FAILURES + 1)); }

echo "=================================================================="
echo " Mosto键盘 (Mosto Works) — Independent Binary Zero-Network Audit"
echo "=================================================================="
DISPLAY_TARGET="$(basename "$APPEX_DIR")/MossOttoKeyboardExt"
if [[ -n "$APP_DIR" ]]; then
  DISPLAY_TARGET="$(basename "$APP_DIR")/PlugIns/$DISPLAY_TARGET"
fi
echo "Audited Keyboard Extension : $DISPLAY_TARGET"
echo "Keyboard Binary SHA-256    : $(shasum -a 256 "$APPEX_BIN" | awk '{print $1}')"
if [[ -n "$APP_DIR" && -f "$APP_DIR/MossOttoKeyboard" ]]; then
  echo "Companion App SHA-256      : $(shasum -a 256 "$APP_DIR/MossOttoKeyboard" | awk '{print $1}')"
fi
if [[ -f "$APPEX_DIR/lexicon.bin" ]]; then
  echo "Offline Lexicon SHA-256    : $(shasum -a 256 "$APPEX_DIR/lexicon.bin" | awk '{print $1}')"
fi
if [[ -f "$APPEX_DIR/grammar.gram" ]]; then
  echo "Offline Grammar SHA-256    : $(shasum -a 256 "$APPEX_DIR/grammar.gram" | awk '{print $1}')"
fi
if [[ -f "$APPEX_DIR/english.bin" ]]; then
  echo "Offline English SHA-256    : $(shasum -a 256 "$APPEX_DIR/english.bin" | awk '{print $1}')"
fi
if [[ -f "$APPEX_DIR/strokes.bin" ]]; then
  echo "Offline Strokes SHA-256    : $(shasum -a 256 "$APPEX_DIR/strokes.bin" | awk '{print $1}')"
fi
if [[ -f "$APPEX_DIR/variants.bin" ]]; then
  echo "Offline Variants SHA-256   : $(shasum -a 256 "$APPEX_DIR/variants.bin" | awk '{print $1}')"
fi
if [[ -f "$APPEX_DIR/neural_lm.bin" ]]; then
  echo "Offline NeuralLM SHA-256   : $(shasum -a 256 "$APPEX_DIR/neural_lm.bin" | awk '{print $1}')"
fi
if [[ -f "$APPEX_DIR/neural_v3.bin" ]]; then
  echo "Offline NeuralV3 SHA-256   : $(shasum -a 256 "$APPEX_DIR/neural_v3.bin" | awk '{print $1}')"
fi
if [[ -f "$APPEX_DIR/neural_v4.bin" ]]; then
  echo "Offline NeuralV4 SHA-256   : $(shasum -a 256 "$APPEX_DIR/neural_v4.bin" | awk '{print $1}')"
fi
if [[ -f "$APPEX_DIR/syntax_v4.bin" ]]; then
  echo "Offline SyntaxV4 SHA-256   : $(shasum -a 256 "$APPEX_DIR/syntax_v4.bin" | awk '{print $1}')"
fi
if [[ -f "$APPEX_DIR/rank_v4.bin" ]]; then
  echo "Offline RankV4 SHA-256     : $(shasum -a 256 "$APPEX_DIR/rank_v4.bin" | awk '{print $1}')"
fi
if [[ -f "$APPEX_DIR/semantic_v4.bin" ]]; then
  echo "Offline SemanticV4 SHA-256 : $(shasum -a 256 "$APPEX_DIR/semantic_v4.bin" | awk '{print $1}')"
fi
if [[ -f "$APPEX_DIR/symbol_hints.txt" ]]; then
  echo "Offline SymbolHints SHA-256: $(shasum -a 256 "$APPEX_DIR/symbol_hints.txt" | awk '{print $1}')"
fi
echo "------------------------------------------------------------------"

# 1. Keyboard Extension Linked Frameworks (otool -L)
EXT_LIBS="$(otool -L "$APPEX_BIN")"
if echo "$EXT_LIBS" | grep -E "CFNetwork|Network\.framework|WebKit|SafariServices|StoreKit|AdSupport|AppTrackingTransparency|GameKit|Social" >/dev/null 2>&1; then
  fail "keyboard.otool_zero_network_and_tracking_frameworks" "$EXT_LIBS"
else
  pass "keyboard.otool_zero_network_and_tracking_frameworks"
fi

# 2. Keyboard Extension Imported Symbols (nm -u): zero HTTP, sockets, or clipboard
EXT_SYMS="$(nm -u "$APPEX_BIN" 2>/dev/null || true)"
if echo "$EXT_SYMS" | grep -E "NSURLSession|NSURLConnection|nw_connection|SCNetworkReachability|CFSocket|CFStreamCreatePairWithSocket|_socket$|_connect$|UIPasteboard" >/dev/null 2>&1; then
  fail "keyboard.nm_zero_socket_and_pasteboard_symbols" "Forbidden network/socket/pasteboard symbol imported"
else
  pass "keyboard.nm_zero_socket_and_pasteboard_symbols"
fi

# 3. Keyboard Extension Entitlements: zero network client/server & zero shared App Group container
EXT_ENT="$(codesign -d --entitlements :- "$APPEX_DIR" 2>/dev/null || true)"
if echo "$EXT_ENT" | grep -E "com\.apple\.security\.network\.client|com\.apple\.security\.network\.server|com\.apple\.security\.application-groups" >/dev/null 2>&1; then
  fail "keyboard.codesign_zero_network_and_zero_appgroup" "$EXT_ENT"
else
  pass "keyboard.codesign_zero_network_and_zero_appgroup"
fi

# 4. Privacy Manifest (PrivacyInfo.xcprivacy) verification for BOTH Keyboard Extension and Companion App
verify_privacy_manifest() {
  local label="$1"
  local plist="$2"
  if [[ ! -f "$plist" ]]; then
    fail "manifest.${label}_exists" "Missing $plist"
    return
  fi
  if grep -q "<key>NSPrivacyTracking</key>" "$plist" && \
     grep -A1 "<key>NSPrivacyTracking</key>" "$plist" | grep -q "<false/>"; then
    pass "manifest.${label}_privacy_tracking_false"
  else
    fail "manifest.${label}_privacy_tracking_false" "NSPrivacyTracking is not false in $plist"
  fi
  if grep -A2 "<key>NSPrivacyCollectedDataTypes</key>" "$plist" | grep -q "<array/>"; then
    pass "manifest.${label}_zero_collected_data_types"
  else
    fail "manifest.${label}_zero_collected_data_types" "NSPrivacyCollectedDataTypes is not empty in $plist"
  fi
}

verify_privacy_manifest "keyboard" "$APPEX_DIR/PrivacyInfo.xcprivacy"
if [[ -n "$APP_DIR" ]]; then
  verify_privacy_manifest "companion" "$APP_DIR/PrivacyInfo.xcprivacy"
fi

# 5. Companion App Binary & Entitlements Isolation (zero CFNetwork / Network / URLSession / WebKit / AdSupport / App Groups; only Apple StoreKit allowed)
if [[ -n "$APP_DIR" && -f "$APP_DIR/MossOttoKeyboard" ]]; then
  APP_LIBS="$(otool -L "$APP_DIR/MossOttoKeyboard")"
  if echo "$APP_LIBS" | grep -E "CFNetwork|Network\.framework|WebKit|SafariServices|AdSupport|AppTrackingTransparency" >/dev/null 2>&1; then
    fail "companion.otool_zero_network_webview_and_ad_tracking" "$APP_LIBS"
  else
    pass "companion.otool_zero_network_webview_and_ad_tracking"
  fi
  APP_SYMS="$(nm -u "$APP_DIR/MossOttoKeyboard" 2>/dev/null || true)"
  if echo "$APP_SYMS" | grep -E "NSURLSession|NSURLConnection|WKWebView|SFSafariViewController" >/dev/null 2>&1; then
    fail "companion.nm_zero_urlsession_and_webview" "Forbidden URLSession/WebView symbol imported by Companion App"
  else
    pass "companion.nm_zero_urlsession_and_webview"
  fi
  APP_ENT="$(codesign -d --entitlements :- "$APP_DIR" 2>/dev/null || true)"
  if echo "$APP_ENT" | grep -E "com\.apple\.security\.application-groups" >/dev/null 2>&1; then
    fail "companion.codesign_zero_appgroup" "$APP_ENT"
  else
    pass "companion.codesign_zero_appgroup"
  fi
fi

echo "------------------------------------------------------------------"
if [[ "$FAILURES" -gt 0 ]]; then
  echo "AUDIT FAILED ($FAILURES violation(s))"
  exit 1
fi
echo "ALL INDEPENDENT BINARY PRIVACY & ZERO-NETWORK CHECKS PASSED (0 violations)"
