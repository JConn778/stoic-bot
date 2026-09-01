#!/usr/bin/env bash
# Find (and optionally undo) the environment variables that make Anthropic-aware
# apps talk to a local model instead of Anthropic.
#
# Why this exists: the common recipe for running other tools against Ollama is
#     export ANTHROPIC_BASE_URL=http://localhost:11434
#     export ANTHROPIC_AUTH_TOKEN=ollama
# set globally. Every Anthropic-aware tool on the machine then points at Ollama
# holding a placeholder credential, and signing in fails. It looks like Ollama
# broke the app; really a shell profile did.
#
# Stoic-bot never sets these. It reads only STOIC_* from its own .env.
#
#   bash scripts/doctor.sh          report only, changes nothing
#   bash scripts/doctor.sh --fix    comment out the redirects and unset them
#
# What counts as a problem is decided by VALUE, not by variable name. A base URL
# pointing at api.anthropic.com is correct and is left alone; so is a corporate
# gateway, which is merely reported. Only a redirect to this machine, and the
# placeholder token that accompanies it, are treated as damage — because
# flagging a legitimate setting would send someone to delete something they
# need, which is its own kind of breakage.
#
# --fix backs up every file it edits to <file>.bak-<timestamp> and only ever
# comments lines out. It never deletes a file and never touches another line.

set -uo pipefail

FIX=0
[ "${1:-}" = "--fix" ] && FIX=1

STAMP=$(date +%Y%m%d-%H%M%S)
PROBLEMS=0
REVIEW=0
FIXED=0
SETTINGS_HIT=0

bold=$(tput bold 2>/dev/null || printf '')
red=$(tput setaf 1 2>/dev/null || printf '')
yellow=$(tput setaf 3 2>/dev/null || printf '')
green=$(tput setaf 2 2>/dev/null || printf '')
dim=$(tput dim 2>/dev/null || printf '')
off=$(tput sgr0 2>/dev/null || printf '')

say()    { printf '%s\n' "$*"; }
bad()    { PROBLEMS=$((PROBLEMS + 1)); printf '  %s✗%s %s\n' "$red" "$off" "$*"; }
review() { REVIEW=$((REVIEW + 1));   printf '  %s?%s %s\n' "$yellow" "$off" "$*"; }
ok()     { printf '  %s✓%s %s\n' "$green" "$off" "$*"; }
note()   { printf '     %s%s%s\n' "$dim" "$*" "$off"; }

# A URL that points at this machine is the redirect we are hunting.
is_local_url() {
  case "$(printf '%s' "$1" | tr 'A-Z' 'a-z')" in
    *localhost*|*127.0.0.1*|*0.0.0.0*|*"[::1]"*|*host.docker.internal*) return 0 ;;
    *) return 1 ;;
  esac
}
is_anthropic_url() {
  case "$(printf '%s' "$1" | tr 'A-Z' 'a-z')" in
    *anthropic.com*) return 0 ;;
    *) return 1 ;;
  esac
}
# The tokens these guides tell you to use. A real token is none of these.
is_placeholder_token() {
  case "$(printf '%s' "$1" | tr 'A-Z' 'a-z' | tr -d '"'\''')" in
    ollama|local|localhost|dummy|none|placeholder|fake|test|xxx|unused|na|n/a) return 0 ;;
    *) return 1 ;;
  esac
}

say ""
say "${bold}Is anything redirecting your Anthropic apps?${off}"
say ""

# ---------------------------------------------------------------- 1. this shell
say "${bold}1. This terminal session${off}"
shell_clean=1
url="${ANTHROPIC_BASE_URL:-}"
if [ -n "$url" ]; then
  shell_clean=0
  if is_local_url "$url"; then
    bad "ANTHROPIC_BASE_URL=$url"
    note "Points at this machine. This is the one that breaks signing in."
  elif is_anthropic_url "$url"; then
    ok "ANTHROPIC_BASE_URL=$url  (this is Anthropic — correct, leave it)"
    shell_clean=1
  else
    review "ANTHROPIC_BASE_URL=$url"
    note "Not Anthropic and not this machine — a gateway or proxy. Only you"
    note "know if that is deliberate. Not changed."
  fi
fi
tok="${ANTHROPIC_AUTH_TOKEN:-}"
if [ -n "$tok" ]; then
  if is_placeholder_token "$tok"; then
    bad "ANTHROPIC_AUTH_TOKEN=$tok"
    note "A placeholder, not a credential. Remove it."
    shell_clean=0
  else
    review "ANTHROPIC_AUTH_TOKEN is set (value hidden)"
    note "Could be a real enterprise token. Not changed."
    shell_clean=0
  fi
fi
[ "$shell_clean" -eq 1 ] && [ -z "$tok" ] && ok "clean"
say ""

# ------------------------------------------------------------- 2. shell profiles
say "${bold}2. Shell startup files${off}"
profile_clean=1

for f in "$HOME/.zshrc" "$HOME/.zprofile" "$HOME/.zshenv" "$HOME/.bashrc" \
         "$HOME/.bash_profile" "$HOME/.profile"; do
  [ -f "$f" ] || continue
  matches=$(grep -nE "^[[:space:]]*(export[[:space:]]+)?(ANTHROPIC_BASE_URL|ANTHROPIC_AUTH_TOKEN)=" "$f" 2>/dev/null)
  [ -z "$matches" ] && continue

  # Does this file set a local redirect? If so, a token beside it belongs to
  # the same recipe and goes with it.
  file_is_redirect=0
  while IFS= read -r line; do
    value="${line#*=}"
    case "$line" in
      *ANTHROPIC_BASE_URL=*) is_local_url "$value" && file_is_redirect=1 ;;
    esac
  done <<< "$matches"

  bad_lines=""
  while IFS= read -r line; do
    lineno="${line%%:*}"
    body="${line#*:}"
    value="${body#*=}"
    case "$body" in
      *ANTHROPIC_BASE_URL=*)
        if is_local_url "$value"; then
          profile_clean=0
          bad "$f line $lineno: $(printf '%s' "$body" | sed 's/^[[:space:]]*//')"
          bad_lines="$bad_lines $lineno"
        elif is_anthropic_url "$value"; then
          : # correct; say nothing
        else
          profile_clean=0
          review "$f line $lineno: $(printf '%s' "$body" | sed 's/^[[:space:]]*//')"
          note "Not this machine — left alone."
        fi
        ;;
      *ANTHROPIC_AUTH_TOKEN=*)
        if is_placeholder_token "$value" || [ "$file_is_redirect" -eq 1 ]; then
          profile_clean=0
          bad "$f line $lineno: $(printf '%s' "$body" | sed 's/^[[:space:]]*//')"
          bad_lines="$bad_lines $lineno"
        else
          profile_clean=0
          review "$f line $lineno: sets ANTHROPIC_AUTH_TOKEN"
          note "Could be a real token — left alone."
        fi
        ;;
    esac
  done <<< "$matches"

  if [ "$FIX" -eq 1 ] && [ -n "$bad_lines" ]; then
    cp "$f" "$f.bak-$STAMP"
    for n in $bad_lines; do
      # Comment out rather than delete: nothing is lost, and the change is
      # obvious to anyone who opens the file later.
      sed -i.tmp "${n}s|^|# disabled by Stoic-bot doctor $STAMP: |" "$f"
      FIXED=$((FIXED + 1))
    done
    rm -f "$f.tmp"
    note "commented out · backup at $f.bak-$STAMP"
  fi
done
[ "$profile_clean" -eq 1 ] && ok "clean"
say ""

# ------------------------------------------------- 3. launchctl (macOS GUI apps)
say "${bold}3. macOS system environment (launchctl)${off}"
if command -v launchctl >/dev/null 2>&1; then
  launch_clean=1
  lurl=$(launchctl getenv ANTHROPIC_BASE_URL 2>/dev/null)
  ltok=$(launchctl getenv ANTHROPIC_AUTH_TOKEN 2>/dev/null)
  if [ -n "$lurl" ] && is_local_url "$lurl"; then
    launch_clean=0
    bad "ANTHROPIC_BASE_URL=$lurl"
    [ "$FIX" -eq 1 ] && launchctl unsetenv ANTHROPIC_BASE_URL && \
      note "unset" && FIXED=$((FIXED + 1))
  elif [ -n "$lurl" ]; then
    ok "ANTHROPIC_BASE_URL=$lurl  (not a local redirect — left alone)"
  fi
  if [ -n "$ltok" ] && is_placeholder_token "$ltok"; then
    launch_clean=0
    bad "ANTHROPIC_AUTH_TOKEN=$ltok"
    [ "$FIX" -eq 1 ] && launchctl unsetenv ANTHROPIC_AUTH_TOKEN && \
      note "unset" && FIXED=$((FIXED + 1))
  fi
  if [ "$launch_clean" -eq 1 ]; then
    ok "clean"
  else
    note "This is the one that reaches apps opened from the Dock. Fixing your"
    note ".zshrc alone would NOT have cleared it."
    note "Quit and reopen the app for this to take effect."
  fi
else
  ok "not macOS — nothing to check here"
fi
say ""

# ------------------------------------------------------- 4. Claude settings.json
say "${bold}4. Claude settings${off}"
settings_clean=1
for s in "$HOME/.claude/settings.json" "$HOME/.claude/settings.local.json"; do
  [ -f "$s" ] || continue
  matches=$(grep -nE "ANTHROPIC_BASE_URL|ANTHROPIC_AUTH_TOKEN" "$s" 2>/dev/null)
  [ -z "$matches" ] && continue
  # Only a local redirect in here is damage.
  if grep -qiE "(localhost|127\.0\.0\.1|0\.0\.0\.0)" "$s" 2>/dev/null; then
    settings_clean=0
    SETTINGS_HIT=1
    bad "$s sets an Anthropic variable to a local address"
    printf '     %s%s%s\n' "$dim" "$(printf '%s' "$matches" | head -4)" "$off"
    note "NOT edited automatically: this is JSON, and a bad edit would stop the"
    note "app reading its settings at all. Open that file and delete those keys"
    note "from the \"env\" block yourself."
  else
    ok "$s mentions Anthropic variables, but not a local address — left alone"
  fi
done
[ "$settings_clean" -eq 1 ] && ok "clean"
say ""

# ------------------------------------------------------------------- the verdict
say "${bold}────────────────────────────────────────────────────────${off}"
if [ "$PROBLEMS" -eq 0 ]; then
  say "${green}${bold}Nothing is redirecting your Anthropic apps.${off}"
  [ "$REVIEW" -gt 0 ] && say "($REVIEW setting(s) marked ? are yours to judge — nothing was changed.)"
  say ""
  say "Installing Ollama alone never causes this — only those exports do."
  say "Stoic-bot never sets them: it reads STOIC_* from its own .env."
  exit 0
fi

say "${yellow}${bold}Found $PROBLEMS redirect(s).${off}"
if [ "$FIX" -eq 1 ]; then
  say "Disabled $FIXED of them. Backups sit beside each file it changed."
  say ""
  say "${bold}Now, in this order:${off}"
  say "  1. Close this terminal window and open a new one."
  say "  2. Quit the Claude app completely (Cmd-Q, not just the window)."
  say "  3. Reopen it and sign in."
  [ "$SETTINGS_HIT" -eq 1 ] && \
    say "  ${red}Before that:${off} edit the settings.json shown above by hand."
else
  say ""
  say "Nothing has been changed. To disable them:"
  say "    ${bold}bash scripts/doctor.sh --fix${off}"
  say "It backs up each file first and only comments lines out."
fi
exit 1
