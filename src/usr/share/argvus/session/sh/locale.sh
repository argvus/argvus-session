# shellcheck shell=sh
ARGVUS_COMMANDS_DIR="${ARGVUS_COMMANDS_DIR:-/usr/lib/argvus/commands}"

# Read assignments as data, never source a user-owned configuration as code.
locale_user_settings() {
  _locale_config="${XDG_CONFIG_HOME:-$HOME/.config}/locale.conf"
  [ -r "$_locale_config" ] || return 0
  awk '
    /^[[:space:]]*#/ { next }
    {
      position = index($0, "=")
      if (!position) next
      key = substr($0, 1, position - 1)
      sub(/^[[:space:]]+/, "", key)
      if (key !~ /^(LANG|LC_CTYPE|LC_NUMERIC|LC_TIME|LC_COLLATE|LC_MONETARY|LC_PAPER|LC_NAME|LC_ADDRESS|LC_TELEPHONE|LC_MEASUREMENT|LC_IDENTIFICATION)$/) next
      value = substr($0, position + 1)
      sub(/^[[:space:]]+/, "", value)
      sub(/[[:space:]]+$/, "", value)
      gsub(/^["\047]|["\047]$/, "", value)
      if (value != "null" && value ~ /^[a-zA-Z0-9_.@-]+$/) print key "=" value
    }
  ' "$_locale_config"
}

locale_user_lang() {
  locale_user_settings | awk -F= '
    $1 == "LANG" { language = $2 }
    END { print language != "" ? language : "en_US.UTF-8" }
  '
}

locale_user_application_language() {
  _locale_config="${XDG_CONFIG_HOME:-$HOME/.config}/locale.conf"
  [ -r "$_locale_config" ] || return 0
  awk '
    /^[[:space:]]*#/ { next }
    {
      position = index($0, "=")
      if (!position) next
      key = substr($0, 1, position - 1)
      sub(/^[[:space:]]+/, "", key)
      sub(/[[:space:]]+$/, "", key)
      if (key != "ARGVUS_LANGUAGE") next
      value = substr($0, position + 1)
      sub(/^[[:space:]]+/, "", value)
      sub(/[[:space:]]+$/, "", value)
      gsub(/^["\047]|["\047]$/, "", value)
      if (value ~ /^[a-zA-Z0-9_-]+$/) language = value
    }
    END { print language }
  ' "$_locale_config"
}

# Call before importing the environment or starting any desktop component.
locale_apply() {
  _timezone_config="${XDG_CONFIG_HOME:-$HOME/.config}/environment.d/20-timezone.conf"
  if [ -r "$_timezone_config" ]; then
    _timezone_value="$(awk -F= '$1 == "TZ" && $2 ~ /^[a-zA-Z0-9_+\/-]+$/ { zone = $2 } END { print zone }' "$_timezone_config")"
    case "$_timezone_value" in
      ''|/*|*..*) ;;
      *) if [ -f "/usr/share/zoneinfo/$_timezone_value" ]; then export TZ="$_timezone_value"; fi ;;
    esac
  fi
  LANG="$(locale_user_lang)"
  _locale_available="$(locale -a 2>/dev/null | tr '[:upper:]' '[:lower:]' | tr -d '-')"
  _locale_requested="$(printf '%s' "$LANG" | tr '[:upper:]' '[:lower:]' | tr -d '-')"
  if ! printf '%s\n' "$_locale_available" | grep -Fxiq -- "$_locale_requested"; then
    if printf '%s\n' "$_locale_available" | grep -Fxiq 'en_us.utf8'; then
      LANG=en_US.UTF-8
    else
      LANG=C.UTF-8
    fi
  fi
  # The ARGVUS language also selects the translations of gettext applications
  # such as Nautilus. The Control Center applies the same rule when the
  # language changes during a session.
  _locale_language="$(locale_user_application_language)"
  if [ -n "$_locale_language" ]; then
    _locale_language="$(printf '%s' "$_locale_language" | tr '-' '_')"
  else
    _locale_language="${LANG%%.*}"
  fi
  # Empty values also clear stale variables in the D-Bus activation environment.
  export LANG LC_ALL='' LC_MESSAGES="$LANG" LANGUAGE="$_locale_language"
  for _locale_category in LC_CTYPE LC_NUMERIC LC_TIME LC_COLLATE LC_MONETARY LC_PAPER LC_NAME LC_ADDRESS LC_TELEPHONE LC_MEASUREMENT LC_IDENTIFICATION; do
    export "$_locale_category="
  done
  while IFS='=' read -r _locale_category _locale_value; do
    case "$_locale_category" in
      LC_CTYPE|LC_NUMERIC|LC_TIME|LC_COLLATE|LC_MONETARY|LC_PAPER|LC_NAME|LC_ADDRESS|LC_TELEPHONE|LC_MEASUREMENT|LC_IDENTIFICATION)
        export "$_locale_category=$_locale_value" ;;
    esac
  done <<EOF
$(locale_user_settings)
EOF
}

locale_detect() {
  if command -v argvus >/dev/null 2>&1; then
    argvus i18n locale
    return
  fi
  _locale_application_language="$(locale_user_application_language)"
  if [ -n "$_locale_application_language" ]; then
    case "$_locale_application_language" in
      ar|bn-BD|hi-IN|id-ID|pt-PT|tr-TR|ur-PK|vi-VN|de-DE|en-US|es-ES|fr-FR|it-IT|ja-JP|ko-KR|pt-BR|ru-RU|zh-CN)
        printf '%s\n' "$_locale_application_language"
        return ;;
    esac
  fi
  case "$(locale_user_lang)" in
    ar*|AR*) printf '%s\n' "ar" ;;
    bn*|BN*) printf '%s\n' "bn-BD" ;;
    hi*|HI*) printf '%s\n' "hi-IN" ;;
    id*|ID*) printf '%s\n' "id-ID" ;;
    pt_PT*|pt-PT*) printf '%s\n' "pt-PT" ;;
    pt_*|pt-*) printf '%s\n' "pt-BR" ;;
    es_*|es-*) printf '%s\n' "es-ES" ;;
    fr_*|fr-*) printf '%s\n' "fr-FR" ;;
    it_*|it-*) printf '%s\n' "it-IT" ;;
    de_*|de-*) printf '%s\n' "de-DE" ;;
    ru_*|ru-*) printf '%s\n' "ru-RU" ;;
    ja_*|ja-*) printf '%s\n' "ja-JP" ;;
    ko_*|ko-*) printf '%s\n' "ko-KR" ;;
    tr_*|tr-*) printf '%s\n' "tr-TR" ;;
    ur_*|ur-*) printf '%s\n' "ur-PK" ;;
    vi_*|vi-*) printf '%s\n' "vi-VN" ;;
    zh_TW*|zh_HK*|zh_MO*|zh-Hant*|zh-TW*|zh-HK*|zh-MO*) printf '%s\n' "en-US" ;;
    zh_*|zh-*) printf '%s\n' "zh-CN" ;;
    *) printf '%s\n' "en-US" ;;
  esac
}

locale_is_pt() {
  case "$(locale_detect)" in
    pt*) return 0 ;;
    *) return 1 ;;
  esac
}

argvus_tr() {
  if command -v argvus >/dev/null 2>&1; then
    argvus i18n get "$@"
    return
  fi
  printf '%s\n' "$2"
}
