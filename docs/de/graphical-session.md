---
title: Grafische Sitzung
description: Starten Sie ARGVUS über einen grafischen Anmeldefluss.
---
Der grafische Einstiegspunkt ist `argvus session`. Er legt die Sitzungsumgebung fest und delegiert an `argvus start`, das sie in den Benutzermanager importiert, die verpackte oder benutzerspezifische Hyprland-Lua-Konfiguration überprüft, erkannte Grafikeinstellungen anwendet, Hyprland startet und auf die Bereitschaft des Compositors wartet.

Protokolle werden in `~/.local/state/argvus/session.log` geschrieben. Der Begrüßungsbildschirm läuft vor der Anmeldung als eigener Benutzer, daher wird seine Pre-Login-Ausgabe in `/run/argvus-greeter/session.log` aufbewahrt und bei Sitzungsbeginn zu `session.log` hinzugefügt. Überprüfen Sie diese Datei zuerst, wenn eine Startwarnung von Hyprland nicht im Sitzungsprotokoll erscheint.

Die Sitzung stellt sicher, dass die Shell-Umgebungsvariable `PATH` auf einen sinnvollen Standardwert gesetzt wird, auch wenn der Login-Manager (wie greetd mit `source_profile=false`) keine angibt. Dies garantiert, dass Dienstprogramme wie `hyprland-dialog`, die von Hyprland beim Start verwendet werden, von Kindprozessen gefunden werden können.

Nachdem Hyprland bereit ist, startet `argvus sessionctl` `argvus-session.target`. Dieses Ziel startet die Taskleiste, die Systemsteuerung, Benachrichtigungen, den Hintergrund, die Leerlaufbehandlung, die Zwischenablage, den SSH-Agenten, den Secret-Service-Anbieter und zugehörige Dienste. Das Ziel ist erreicht, sobald seine Vorbereitungseinheiten (`argvus-config`, `argvus-session-prepare`, `argvus-session-reload`) abgeschlossen sind; es wartet nicht auf die Dienste, die es anfordert. Ein einzelner Lade-Spinning-Kreis bleibt auf dem Bildschirm von der Übergabe nach dem Login, bis der Hintergrund sowie die Taskleiste auf dem Bildschirm angezeigt werden, wobei noch startende Einheiten mitgezählt werden (höchstens 1,5 Sekunden länger). Bevor Hyprland gestartet wird, fügt `argvus-start` die Konfigurationsprojektion (`argvus-config.service`) in die Warteschlange ein, die dann während des Compositor-Starts ausgeführt wird, und fordert die DRM-Übergabeoberfläche des Greeters auf, das Display freizugeben (`/usr/lib/argvus/greeter/handoff --send release`); wenn diese Oberfläche läuft, aktiviert sie zuerst die Sitzung mit `loginctl activate`, sodass Hyprland niemals auf einer VT im Hintergrund startet. Der Sitzungsspinner weist dann die Oberfläche an, die Überlagerung zu entfernen, die die ersten Frames von Hyprland verborgen hat.

Taskleiste und Telemetrie sind unabhängige Oberflächen im Quickshell-Prozess von `argvus-shell.service`. Die Dienste `argvus-taskbar.service` und `argvus-widget-telemetry.service` steuern die einzelnen Oberflächen. Jeder Start von `argvus-shell.service` startet auch diese Oberflächen, sodass sie zurückkehren, wenn die Shell neu gestartet wird; ein deaktiviertes Telemetrie-Widget bleibt aus. Ein Neustart von `argvus-session.target` startet nur die laufenden Einheiten neu: Fehlt die Taskleiste, führen Sie `systemctl --user start argvus-session.target` aus.

Nachdem der Desktop bereit ist, führt die Sitzung `argvus welcome --if-needed` für TTY, ARGVUS Greeter und andere Anmelde-Manager aus. Sie öffnet die integrierte Control Center-Willkommensseite, es sei denn, es existieren pro Benutzer Fortschrittsaufzeichnungen `opened`, Abschluss oder Verwerfen. Die erste erfolgreiche Darstellung speichert `opened` in `${XDG_STATE_HOME:-$HOME/.local/state}/argvus/welcome/progress.json`, wodurch ein erneutes Öffnen bei späteren Anmeldungen verhindert wird. Sie hängt nicht von `/etc/skel` ab. Bestehende Konten ohne diesen Eintrag erhalten ebenfalls ein automatisches Öffnen. Fehler vor der Darstellung erlauben einen weiteren Versuch bei der nächsten Anmeldung. Manuelles `argvus welcome` bleibt verfügbar.

`PATH` erhält auch `~/.local/bin` und `~/.cargo/bin` an den Anfang, wenn diese Verzeichnisse existieren, sodass dort installierte Werkzeuge für den Kompositor und die Dienste sichtbar sind. `EDITOR` und `VISUAL` sind auf den Standard-Terminal-Editor aus den Standard-Apps des Kontrollzentrums (`TERMINAL_EDITOR`) gesetzt, und sie werden an den systemd-Benutzermanager, die D-Bus-Aktivierung und Hyprland exportiert, sodass Terminals und Dienste, die aus der Sitzung gestartet werden, sie erben. Der SSH-Agent (`argvus-ssh-agent.service`, von `openssh`) hört auf `$XDG_RUNTIME_DIR/ssh-agent.socket` und veröffentlicht `SSH_AUTH_SOCK` an den Benutzermanager. Wenn der ARGVUS-Agent startet, ersetzt er `SSH_AUTH_SOCK` im Benutzermanager. Wenn ein anderer Agent wie gnome-keyring oder gcr die Socket besitzen soll, deaktivieren Sie die ARGVUS-Einheit mit `systemctl --user mask argvus-ssh-agent.service`. Sie wird gestoppt, wenn Hyprland beendet wird, sodass diese Oberflächen nach dem Logout nicht als verwaiste Prozesse verbleiben.

Der Secret-Service-Anbieter ist `argvus-secret-service.service`. Er startet den Upstream `gnome-keyring-daemon.service` nur mit der `secrets`-Komponente, daher stellt er keine SSH-Schlüssel bereit und `SSH_AUTH_SOCK` bleibt im Besitz von `argvus-ssh-agent.service`. Die Einheit wird übersprungen, wenn `gnome-keyring` nicht installiert ist. Das Paket deklariert `gnome-keyring` als optionale Abhängigkeit, ebenso wie `argvus-taskbar-calendar`, das seine CalDAV-Passwörter dort speichert. ARGVUS ändert PAM nicht, daher wird der Schlüsselbund beim Login nicht entsperrt: Die erste Anwendung, die ihn verwendet, fragt nach dem Schlüsselbund-Passwort, und die Login-Sammlung wird dann erstellt. Prüfen Sie den Status mit `argvus sessionctl secret-service-status`, das fehlend, gestoppt, laufend, gesperrt oder entsperrt meldet. Um KWallet oder KeePassXC stattdessen den Secret Service besitzen zu lassen, deaktivieren Sie die ARGVUS-Einheit mit `systemctl --user mask argvus-secret-service.service`; der Anbieter wird gestoppt, wenn die Sitzung beendet wird.

Die Sitzung importiert auch ihre Wayland- und Desktop-Umgebungsvariablen in den systemd-Benutzermanager. Um eine laufende Sitzung zu überprüfen oder neu zu laden:

```sh
argvus sessionctl status
argvus sessionctl logs
argvus sessionctl reload
```

Um den Quickshell-Host sowie Taskbar und Telemetry neu zu starten und anschließend Hyprland neu zu laden, führen Sie Folgendes aus:

Dabei wird auch der Fenstermanagementdienst neu gestartet, damit aktualisierter Code aus dem Paket `argvus` geladen wird; die Registrierung minimierter Fenster bleibt erhalten.

```sh
systemctl --user restart argvus-refresh.service
```

`reload` wendet die Generation an, die bereits festgeschrieben wurde. Wenn ein Befehl wie `argvus config apply-theme`, `accent`, `set`/`patch` oder eine Widget-Telemetrie-Blockänderung nur die Änderung projiziert hat, stellt das Nachladen die betroffenen Verbraucher aus dem Projektionsmanifest wieder her, anstatt erneut zu projizieren. Es projiziert nur, wenn kein ausstehender Plan existiert, zum Beispiel beim Sitzungsstart. Wenn sich kein für die Laufzeit relevantes Segment geändert hat, beendet es sich erfolgreich, ohne Hyprland neu zu laden oder Dienste neu zu starten. Wenn Änderungen vorliegen, wird die Sitzungsintegration erneut angewendet und nur der betroffene Compositor und die Desktop-Oberflächen werden nachgeladen. Der Splash-Bildschirm deckt ein Nachladen nur ab, wenn er eine Oberfläche neu erstellt: ein Neustart einer Taskbar-Leiste (Taskleiste oder Widget-Telemetrie) oder des Kontrollpanels oder des Fallback-`full`-Plans. Theme-, Akzent-, Effekte-, Schriftarten-, Fensterlayout- und Hintergrundbildänderungen werden an Ort und Stelle nachgeladen (`argvus config theme-runtime consumers` und `wallpaper`, Hyprlands `/reload`) ohne ihn. und ein Reload ohne etwas zu tun zeigt nichts. Wiederholte Reloads werden seriell ausgeführt und unveränderte Abschnitte starten ihre Verbraucher nicht neu. `apply-config` ist ein explizites Alias für diesen Vorgang. Wenn es angezeigt wird, ist der Reload-Splash undurchsichtig, während die Arbeit im Gange ist, sodass der Zwischen-Desktop nicht sichtbar wird. Es ist kein Ersatz für das Abmelden, wenn der Compositor oder die Login-Umgebung neu gestartet werden muss.

Wenn die Projektion nicht abgeschlossen werden kann, stoppt der Reload, bevor die Desktop-Oberflächen neu gestartet werden. Überprüfen Sie `argvus sessionctl logs` und führen Sie `argvus config validate` aus, bevor Sie es erneut versuchen; dies verhindert, dass eine fehlgeschlagene Themenprojektion Taskbar, Benachrichtigungen oder die Systemsteuerung mit einer veralteten Mischung von Themes laufen lässt.

Die Standard-Login-Integration ist greetd. Siehe [Greeter](/docs/components/argvus-greeter/) und [Sitzungs-Fehlerbehebung](/docs/user-guide/troubleshooting/session-startup/).

Für den Servicebesitz und die Startsequenz siehe [Runtime lifecycle](/docs/developer-guide/architecture/runtime-lifecycle/).

## Nachtlicht

`argvus-session` hängt von `hyprsunset>=0.4.0` ab und startet den übergeordneten Benutzerservice über das Sitzungziel, ohne einen zweiten Daemon zu aktivieren. `argvus-night-light-init.service` wendet beim Eintritt den gespeicherten Zustand an; der Timer bewertet feste lokale Zeitpläne jede Minute und nach Änderungen von Uhrzeit/Zeitzone. Bei deaktivierter Planung bleiben periodische Prüfungen der manuelle Zustand unverändert. Der übergeordnete Service folgt `graphical-session.target` beim Abmelden.

Das verpackte Drop-in startet Hyprsunset mit `--identity` und service-local `XDG_CONFIG_HOME`/`XDG_CONFIG_DIRS`, die auf `/usr/share/argvus/session/config/night-light` zeigen, dessen Konfiguration keine nativen Profile enthält. Dies vermeidet konkurrierende Scheduler und den Start bei dem Upstream-Standard von 6000 K. Es gilt auch für den Upstream-Dienst außerhalb von ARGVUS, während es installiert ist; persönliche Hyprsunset-Dateien werden beibehalten. Benutzerdefinierte systemd-Overrides können Vorrang haben. Keine Paketinstallation schreibt in HOME. Präferenzen befinden sich in `/displays/night_light`, Overrides in `$XDG_RUNTIME_DIR/argvus/night-light/`; siehe `argvus config display night-light status`.

Die Sitzung lädt LANG aus dem `$XDG_CONFIG_HOME/locale.conf` des angemeldeten Benutzers (Standard `~/.config/locale.conf`), bevor die Umgebung importiert wird. Dies gilt für TTY- und grafische Anmeldemanager. Ist dort `ARGVUS_LANGUAGE` gesetzt, setzt die Sitzung außerdem `LANGUAGE` daraus (ein Bindestrich wird zu einem Unterstrich, `pt-BR` ergibt also `pt_BR`), damit gettext-Anwendungen wie Nautilus die Oberflächensprache von ARGVUS übernehmen; ohne sie stammt `LANGUAGE` aus dem LANG-Präfix. Ändern sich Sprache oder Regionalformat in der Systemsteuerung, werden die Aktivierungsumgebungen aktualisiert und ein laufendes Nautilus wird beendet, sodass sein nächstes Fenster in der neuen Sprache öffnet. Auch das laufende Hyprland wird aktualisiert, sodass Anwendungen aus dem Launcher oder einem Tastenkürzel die neue Sprache verwenden. Andere laufende Anwendungen benötigen eine neue Anmeldung. `/etc/locale.conf` wird nicht geändert.

Ohne einen gültigen Benutzer `LANG` startet die Sitzung auf Englisch, selbst wenn die Hostlokale Portugiesisch ist. Es verwendet `en_US.UTF-8`, wenn es generiert wird, und `C.UTF-8` sonst, ohne eine Benutzerkonfiguration zu erstellen. Die Lokalisierungsauflösung erfolgt vor der Konfigurationsprojektion und dem Desktop-Start. Die Sitzung löscht geerbte `LC_ALL` und ersetzt die Sprachvariablen in den systemd-Benutzer- und D-Bus-Aktivierungsumgebungen, einschließlich `LANGUAGE`. Regionale Kategorien aus derselben locale.conf bleiben erhalten. Legacy-ARGVUS-Sprachdateien werden ignoriert.

Die Sitzung liest die persönliche TZ-Zuweisung aus `$XDG_CONFIG_HOME/environment.d/20-timezone.conf`, bevor Hyprland gestartet wird, und importiert sie in die Benutzer- und D-Bus-Umgebungen. Sie validiert die zoneinfo-Namen und führt die Datei niemals aus. Ein neues Login wendet Zeitzonenänderungen auf Anwendungen an.

## Fenster-Schaltflächen und Anwendungsleiste

Die Minimierung verwendet den reservierten Arbeitsbereich `special:argvus-minimized`. Verwenden Sie diesen Arbeitsbereich nicht manuell. Der Prozess `argvus windows service` zeichnet Identität, ursprünglichen Arbeitsbereich/Monitor, Geometrie, Vollbild/Maximierung und Pinnstatus in einem compositorspezifischen Laufzeit-Register unter `$XDG_RUNTIME_DIR/argvus` auf. Die Aufzeichnungen überleben einen Dienstneustart oder ein Konfigurations-Reload, überschreiten jedoch keine Compositor-Sitzungen. Das Schließen eines Fensters entfernt dessen Aufzeichnung. Wenn ein Monitor verschwindet, erfolgt die Wiederherstellung auf einem verfügbaren Ausgabegerät. Eine fehlende oder ausgefallene Wiederherstellungsleiste verhindert neue Minimierungen; eine fehlgeschlagene Wiederherstellung behält die Aufzeichnung und die Wiederherstellungsleiste bei.

Die Sitzung besitzt `argvus-windows.service` und `argvus-window-bar.service`. Letzterer hält sein Quickshell-Kind im Tile-Modus inaktiv. Das Hyprbars-Plugin wird von `argvus-hyprland` gebündelt, gebaut für die Hyprland 0.57.0 ABI auf x86_64; es ist nicht im Home-Verzeichnis des Benutzers kompiliert. Bauen Sie das Plugin bei einem Compositor-ABI-Update neu.Die Sitzung propagiert die ausgewählte UTF-8-Locale für alle zehn ARGVUS-Sprachen, einschließlich Chinesisch, Japanisch und Koreanisch. Die Katalogauswahl wird von `argvus i18n` gehandhabt; die Verfügbarkeit der System-Locale und die Schriftart-Fallbacks sind getrennte Anforderungen.

### Tastaturlayout

`argvus-keyboard-layout.service` → `argvus-control-panel`

> Tastaturlayout
>
> Geändert zu br

Die Auswahlfenster zeigen den Fortschritt ohne Ladebildschirm der Sitzung. Moduswechsel bereiten die endgültige Taskleistenposition vor dem Neuladen vor; notwendige Neustarts werden in einer systemd-Transaktion gebündelt.

Die Zwischenablage ist standardmäßig aktiv und lässt sich über die Dienstprogrammgruppe der Taskleiste öffnen. Um keine Texte und Bilder mehr zu erfassen, deaktivieren Sie die Option unter Control Center → Appearance → Taskbar → Icons → Optional modules und wählen Sie Apply. Das Symbol verschwindet und der Verlauf ist bis zur erneuten Aktivierung gesperrt. Gespeicherte Einträge bleiben erhalten.
