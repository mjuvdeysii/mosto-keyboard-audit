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
# Earlier builds lack one or both groups. Enforce a complete set on 1.2.1
# even if every new file was accidentally omitted from Copy Bundle Resources.
build="$(plutil -extract CFBundleVersion raw -o - "$APPEX_DIR/Info.plist" 2>/dev/null || true)"
version="$(plutil -extract CFBundleShortVersionString raw -o - "$APPEX_DIR/Info.plist" 2>/dev/null || true)"
has_lattice=0
if [[ "$version" == 1.2.1 || "$version" == 1.3.4 || -e "$APPEX_DIR/lattice_v4.bin" || -e "$APPEX_DIR/choice_v4.bin" ||
      -e "$APPEX_DIR/lead_v4.bin" ||
      ( "$build" =~ ^[1-9][0-9]*$ && "$build" -ge 1042 ) ]]; then
  has_lattice=1
fi
if [[ "$has_lattice" == 1 || "$build" == 1041 || -e "$APPEX_DIR/key_context_v4.bin" || -e "$APPEX_DIR/selection_v4.bin" ||
      -e "$APPEX_DIR/phone_v4.bin" || -e "$APPEX_DIR/mask_v4.bin" ]]; then
  verify_reading_decisions() {
    # v3 tails are bias[32], input[96][32], output[32], twice. Inspect the
    # Float32 magnitude bits directly so od decimal rounding cannot hide a
    # boundary error. 0x43000000 is +128. Both signs of zero count as zero.
    od -v -An -j 3960604 -N 25088 -tu4 "$1" | LC_ALL=C awk '
      {
        for (i = 1; i <= NF; i++) {
          magnitude = $i % 2147483648
          if (magnitude >= 1124073472) exit 1
          slot = n % 3136
          if (slot >= 32 && slot < 3104 && magnitude) hasInput = 1
          if (slot >= 3104 && magnitude) hasOutput = 1
          if (slot == 3135) {
            if (!hasInput || !hasOutput) exit 1
            hasInput = hasOutput = 0
          }
          n++
        }
      }
      END { if (n != 6272) exit 1 }'
  }
  verify_lead_calibration() {
    local path="$1" expected stored
    expected="$(head -c 1152 "$path" | shasum -a 256 | awk '{print $1}')"
    stored="$(od -v -An -j 1152 -N 32 -tx1 "$path" | tr -d '[:space:]')"
    [[ "$expected" == "$stored" ]] || return 1
    # The two output vectors must both be nonempty. Inspect Float32 bits
    # before conversion, just as for the reading decisions above.
    od -v -An -j 32 -N 1120 -tu4 "$path" | LC_ALL=C awk '
      {
        for (i = 1; i <= NF; i++) {
          magnitude = $i % 2147483648
          if (magnitude >= 1124073472) exit 1
          if (n >= 8 && n < 264 && magnitude) inputs = 1
          if (n >= 264 && n < 272 && magnitude) first = 1
          if (n >= 272 && magnitude) second = 1
          n++
        }
      }
      END { if (n != 280 || !inputs || !first || !second) exit 1 }'
  }
  verify_v4_model() {
    local name="$1" label="$2" magic="$3" bytes="$4" path="$APPEX_DIR/$1.bin"
    shift 4
    # Both supported macOS architectures use little-endian UInt32 fields.
    if [[ ! -f "$path" || -L "$path" ]] || [[ "$(wc -c < "$path")" -ne "$bytes" ]] ||
       ! printf '%s\0\0\0\0' "$magic" | head -c 16 | cmp -s - <(head -c 16 "$path") ||
       [[ "$(od -v -An -j 16 -N "$(($# * 4))" -tu4 "$path" | xargs)" != "$*" ]]; then
      fail "keyboard.$name" "missing or invalid model header or length"
      return
    fi
    if [[ -n "$APP_DIR" && -e "$APP_DIR/$name.bin" ]]; then
      fail "companion.$name" "duplicate keyboard resource"
    fi
    if [[ "$name" == lead_v4 ]] && ! verify_lead_calibration "$path"; then
      fail "keyboard.$name" "invalid digest or empty lead calibration weights"
      return
    fi
    if [[ "$name" == reading_v4 && "$1" == 3 ]] && ! verify_reading_decisions "$path"; then
      fail "keyboard.$name" "invalid or empty reading decision weights"
      return
    fi
    printf 'Offline %-12s SHA-256: %s\n' "$label" "$(shasum -a 256 "$path" | awk '{print $1}')"
  }
  verify_v4_model key_context_v4 KeyContextV4 Mosto::KeyCtxV4 1499384 2 6898 6900 64 21642 85000000 81 729 6561
  verify_v4_model phone_v4 PhoneV4 Mosto::PhoneV4 3974024 1 1024 6898 18 96 3 4 192 0 0 0 0
  verify_v4_model selection_v4 SelectionV4 Mosto::SelectV4 7448 1 56
  verify_v4_model mask_v4 MaskV4 Mosto::MaskV4 6040328 1 6898 6901 128 22 64 12 1 256 0 0 0
  if [[ "$has_lattice" == 1 ]]; then
    verify_v4_model lattice_v4 LatticeV4 Mosto::LatV4 2004624 1 1024 6898 48 96 6 1 2 3 4 2 1
    verify_v4_model choice_v4 ChoiceV4 Mosto::ChoiceV4 8472 1 64
    if [[ -e "$APPEX_DIR/duel_v4.bin" || ( "$build" =~ ^[1-9][0-9]*$ && "$build" -ge 1043 ) ]]; then
      verify_v4_model duel_v4 DuelV4 Mosto::DuelV4 4376 1 32
    fi
    if [[ "$version" == 1.3.4 || -e "$APPEX_DIR/lead_v4.bin" || ( "$build" =~ ^[1-9][0-9]*$ && "$build" -ge 1057 ) ]]; then
      verify_v4_model lead_v4 LeadV4 Mosto::LeadV4 1184 1 32 8 2
    fi
    if [[ -e "$APPEX_DIR/reading_v4.bin" || ( "$build" =~ ^[1-9][0-9]*$ && "$build" -ge 1044 ) ]]; then
      # 1050 and 1051 share a marketing version. Only the build identifies
      # whether the complete v2 or v3 reading graph belongs in this archive.
      if [[ "$build" =~ ^[1-9][0-9]*$ && "$build" -ge 1051 ]]; then
        verify_v4_model reading_v4 ReadingV4 Mosto::ReadV4 3985692 3 414 96 2
      elif [[ "$build" =~ ^[1-9][0-9]*$ && "$build" -ge 1045 ]]; then
        verify_v4_model reading_v4 ReadingV4 Mosto::ReadV4 3973148 2 414 96 2
      else
        verify_v4_model reading_v4 ReadingV4 Mosto::ReadV4 471192 1 414 96 2
      fi
    fi
  fi
  notice="$APPEX_DIR/mask_v4-NOTICE.txt"
  if [[ ! -f "$notice" || -L "$notice" ]] ||
     ! grep -Fq 'Modified by Mosto Works from hfl/chinese-electra-180g-small-generator' "$notice" ||
     ! grep -Fq 'google-bert/bert-base-chinese' "$notice"; then
    fail "keyboard.mask_v4" "missing model modification notice"
  else
    echo "Offline MaskNotice SHA-256 : $(shasum -a 256 "$notice" | awk '{print $1}')"
  fi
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
