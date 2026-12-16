---
title: Sessione grafica
description: Avvia ARGVUS tramite un flusso di accesso grafico.
---
Il punto di ingresso grafico è `argvus session`. Imposta l'ambiente della sessione e delega a `argvus start`, che lo importa nel gestore utenti, convalida la configurazione Hyprland Lua pacchettizzata o dell'utente, applica le impostazioni di compatibilità grafica rilevate, avvia Hyprland e attende la prontezza del compositore.

I log vengono scritti in `~/.local/state/argvus/session.log`. Il greeter viene eseguito come utente proprio prima del login, quindi il suo output pre-login viene conservato in `/run/argvus-greeter/session.log` e aggiunto a `session.log` quando la sessione inizia. Controlla prima questo file quando un avviso di avvio da Hyprland non appare nel log della sessione.

La sessione garantisce che la variabile d'ambiente shell `PATH` sia impostata su un valore predefinito sensato anche quando il gestore del login (come greetd con `source_profile=false`) non ne esporta uno. Questo garantisce che le utility come `hyprland-dialog`, utilizzate da Hyprland all'avvio, siano rilevabili dai processi figli.

Dopo che Hyprland è pronto, `argvus sessionctl` avvia `argvus-session.target`. Questo obiettivo avvia la barra delle applicazioni, il Pannello di Controllo, le notifiche, lo sfondo, la gestione dell'inattività, gli appunti, l'agente SSH, il provider del Secret Service e i servizi correlati. Il target viene raggiunto quando terminano le sue unità di preparazione (`argvus-config`, `argvus-session-prepare`, `argvus-session-reload`); non attende i servizi che richiede. Un singolo indicatore di caricamento rimane sullo schermo dal passaggio di login fino a quando lo sfondo e la barra delle applicazioni sono sullo schermo, contando le unità che sono ancora in avvio (al massimo altri 1,5 secondi). Prima di lanciare Hyprland, `argvus-start` mette in coda la proiezione della configurazione (`argvus-config.service`), che poi viene eseguita durante l'avvio del compositore, e chiede alla superficie di passaggio DRM del greeter di rilasciare il display (`/usr/lib/argvus/greeter/handoff --send release`); quando quella superficie è in esecuzione, prima attiva la sessione con `loginctl activate`, quindi Hyprland non parte mai su una VT in background. L'indicatore della sessione poi dice alla superficie di rimuovere la sovrapposizione che nascondeva i primi frame di Hyprland.

La barra delle applicazioni e la telemetria sono superfici indipendenti del processo Quickshell gestito da `argvus-shell.service`. Usa `argvus-taskbar.service` e `argvus-widget-telemetry.service` per controllare ogni superficie. Ogni avvio di `argvus-shell.service` avvia anche queste superfici, che quindi tornano quando la shell viene riavviata; un pannello di telemetria disattivato resta spento. Un riavvio di `argvus-session.target` riavvia solo le unità in esecuzione: se manca la barra delle applicazioni, esegui `systemctl --user start argvus-session.target`.

Dopo che il desktop è pronto, la sessione esegue `argvus welcome --if-needed` per TTY, ARGVUS Greeter e altri gestori di accesso. Apre la pagina di benvenuto del Centro di Controllo integrato a meno che i record di progresso per utente `opened` non indichino completamento o chiusura. Il primo rendering riuscito salva `opened` in `${XDG_STATE_HOME:-$HOME/.local/state}/argvus/welcome/progress.json`, impedendo la riapertura durante accessi successivi. Non dipende da `/etc/skel`. Gli account esistenti senza quel record ricevono comunque un'apertura automatica. I fallimenti prima del rendering consentono un altro tentativo al login successivo. La `argvus welcome` manuale rimane disponibile.

`PATH` ottiene anche `~/.local/bin` e `~/.cargo/bin` all'inizio quando quelle directory esistono, quindi gli strumenti installati lì sono visibili al compositor e ai servizi. `EDITOR` e `VISUAL` sono impostati sull'editor del terminale predefinito dalle app predefinite del Centro di Controllo (`TERMINAL_EDITOR`), e vengono esportati al gestore utente di systemd, all'attivazione D-Bus e a Hyprland, quindi terminali e servizi avviati dalla sessione li ereditano. L'agente SSH (`argvus-ssh-agent.service`, da `openssh`) ascolta su `$XDG_RUNTIME_DIR/ssh-agent.socket` e pubblica `SSH_AUTH_SOCK` al gestore utente. Quando l'agente ARGVUS si avvia, sostituisce `SSH_AUTH_SOCK` nel gestore utente. Se un altro agente come gnome-keyring o gcr dovrebbe possedere il socket, disabilitare l'unità ARGVUS con `systemctl --user mask argvus-ssh-agent.service`. Viene arrestato quando Hyprland esce, quindi queste superfici non rimangono come processi orfani dopo il logout.

Il provider del Secret Service è `argvus-secret-service.service`. Avvia l'upstream `gnome-keyring-daemon.service` solo con il componente `secrets`, quindi non fornisce chiavi SSH e `SSH_AUTH_SOCK` rimane di proprietà di `argvus-ssh-agent.service`. L'unità viene saltata quando `gnome-keyring` non è installato. Il pacchetto dichiara `gnome-keyring` come dipendenza opzionale, e così fa anche `argvus-taskbar-calendar`, che lì memorizza le sue password CalDAV. ARGVUS non modifica PAM, quindi il portachiavi non viene sbloccato al login: la prima applicazione che lo utilizza richiede la password del portachiavi, e la raccolta di login viene creata in quel momento. Verifica lo stato con `argvus sessionctl secret-service-status`, che segnala mancante, fermo, in esecuzione, bloccato o sbloccato. Per permettere a KWallet o KeePassXC di possedere il Secret Service invece, disabilita l'unità ARGVUS con `systemctl --user mask argvus-secret-service.service`; il provider si arresta quando la sessione termina.

La sessione importa anche le sue variabili Wayland e dell'ambiente desktop nel gestore utente di systemd. Per ispezionare o ricaricare una sessione in esecuzione:

```sh
argvus sessionctl status
argvus sessionctl logs
argvus sessionctl reload
```

Per riavviare l’host Quickshell e le superfici Taskbar e Telemetry, quindi ricaricare Hyprland, eseguire:

Riavvia anche il servizio di gestione delle finestre per caricare il codice aggiornato del pacchetto `argvus`, preservando il registro delle finestre minimizzate.

```sh
systemctl --user restart argvus-refresh.service
```

`reload` applica la generazione che era già stata impegnata. Se un comando come `argvus config apply-theme`, `accent`, `set`/`patch` o una modifica del blocco widget-telemetria ha solo proiettato la modifica, il reload ripristina i consumatori interessati dal manifesto della proiezione invece di proiettare di nuovo. Proietta solo quando non esiste un piano in sospeso, ad esempio all'avvio della sessione. Se non è cambiata nessuna sezione rilevante per il runtime, esce con successo senza ricaricare Hyprland o riavviare servizi. Quando ci sono modifiche, riapplica l'integrazione della sessione e ricarica solo i compositori e le superfici del desktop interessate. Lo splash copre un reload solo quando ricrea una superficie: un riavvio di una barra di Taskbar (taskbar o Widget Telemetry) o del Pannello di Controllo, o del piano di fallback `full`. I cambiamenti di tema, accento, effetti, font, layout delle finestre e sfondo vengono ricaricati sul posto (`argvus config theme-runtime consumers` e `wallpaper`, `/reload` di Hyprland) senza di esso. e un ricaricamento senza nulla da fare non mostra nulla. I ricaricamenti ripetuti sono serializzati e le sezioni non modificate non riavviano i loro consumer. `apply-config` è un alias esplicito per questa operazione. Quando viene mostrato, lo splash del ricaricamento è opaco mentre il lavoro è in corso, quindi il desktop intermedio non è esposto. Non è un sostituto del logout quando il compositor o l'ambiente di login devono essere riavviati.

Se la proiezione non può essere completata, il ricaricamento si ferma prima di riavviare le superfici del desktop. Controlla `argvus sessionctl logs` ed esegui `argvus config validate` prima di riprovare; questo previene che una proiezione del tema fallita lasci Taskbar, notifiche o il Pannello di Controllo in esecuzione con una miscela obsoleta di temi.

L'integrazione di login predefinita è greetd. Vedi [Greeter](/docs/components/argvus-greeter/) e [risoluzione problemi della sessione](/docs/user-guide/troubleshooting/session-startup/).

Per la proprietà del servizio e la sequenza di avvio, vedere [Runtime lifecycle](/docs/developer-guide/architecture/runtime-lifecycle/).

## Luce Notturna

`argvus-session` dipende da `hyprsunset>=0.4.0` e avvia il servizio utente a monte tramite l'obiettivo della sessione, senza abilitare un secondo demone. `argvus-night-light-init.service` applica lo stato salvato all'ingresso; il timer valuta gli orari locali fissi ogni minuto e dopo i cambiamenti di orologio/fuso orario. Con la pianificazione disattivata, i controlli periodici lasciano invariato lo stato manuale. Il servizio a monte segue `graphical-session.target` al logout.

Il drop-in confezionato avvia Hyprsunset con `--identity` e service-local `XDG_CONFIG_HOME`/`XDG_CONFIG_DIRS` che punta a `/usr/share/argvus/session/config/night-light`, la cui configurazione non contiene profili nativi. Questo evita scheduler in competizione e l'avvio al valore predefinito upstream di 6000 K. Si applica anche al servizio upstream al di fuori di ARGVUS mentre è installato; i file personali di Hyprsunset sono preservati. Le sovrascritture di systemd degli utenti possono avere la precedenza. Nessuna installazione di pacchetto scrive in HOME. Le preferenze sono in `/displays/night_light`, le sovrascritture in `$XDG_RUNTIME_DIR/argvus/night-light/`; vedere `argvus config display night-light status`.

La sessione carica LANG dal `$XDG_CONFIG_HOME/locale.conf` dell'utente connesso (predefinito `~/.config/locale.conf`) prima di importare l'ambiente. Questo vale per TTY e gestori di login grafico. Se `ARGVUS_LANGUAGE` è impostato lì, la sessione imposta anche `LANGUAGE` da esso (il trattino diventa un underscore, quindi `pt-BR` diventa `pt_BR`), così le applicazioni gettext come Nautilus seguono la lingua dell'interfaccia ARGVUS; senza di esso, `LANGUAGE` deriva dal prefisso di LANG. Quando cambiano la lingua o la localizzazione regionale nel Pannello di Controllo, gli ambienti di attivazione vengono aggiornati e un Nautilus in esecuzione viene chiuso, così la sua prossima finestra si apre nella nuova lingua. Anche Hyprland in esecuzione viene aggiornato, quindi le applicazioni avviate dal launcher o da una scorciatoia usano la nuova lingua. Le altre applicazioni in esecuzione richiedono un nuovo login. `/etc/locale.conf` non viene modificato.

Senza un utente valido `LANG`, la sessione inizia in inglese anche se la localizzazione del computer è impostata su portoghese. Utilizza `en_US.UTF-8` quando viene generata e `C.UTF-8` in altri casi, senza creare una configurazione utente. La risoluzione della localizzazione avviene prima della proiezione della configurazione e dell'avvio del desktop. La sessione cancella `LC_ALL` ereditata e sostituisce le variabili della lingua negli ambienti di attivazione di systemd user e D-Bus, incluso `LANGUAGE`. Le categorie regionali dello stesso locale.conf vengono conservate. I file linguistici ARGVUS legacy vengono ignorati.

La sessione legge l'assegnazione personale di TZ da `$XDG_CONFIG_HOME/environment.d/20-timezone.conf` prima di avviare Hyprland e la importa negli ambienti del servizio utente e di D-Bus. Valida i nomi di zoneinfo e non esegue mai il file. Un nuovo accesso applica le modifiche del fuso orario alle applicazioni.

## Pulsanti delle finestre e barra delle applicazioni

La minimizzazione utilizza lo spazio di lavoro riservato `special:argvus-minimized`. Non utilizzare manualmente quello spazio di lavoro. Il processo `argvus windows service` registra l'identità, lo spazio di lavoro/monitor originale, la geometria, lo stato a schermo intero/massimizzazione e lo stato di pinning in un registro runtime specifico per istanza del compositore sotto `$XDG_RUNTIME_DIR/argvus`. I record sopravvivono a un riavvio del servizio o a un ricaricamento della configurazione, ma non attraversano le sessioni del compositore. La chiusura di una finestra rimuove il suo record. Se un monitor scompare, il ripristino utilizza un'uscita disponibile. Una barra di recupero mancante o guasta impedisce nuove minimizzazioni; un ripristino fallito mantiene il record e la barra di recupero.

La sessione possiede `argvus-windows.service` e `argvus-window-bar.service`. Quest'ultimo mantiene il suo figlio Quickshell inattivo in Tile. Il plugin hyprbars è fornito da `argvus-hyprland`, costruito per l'ABI di Hyprland 0.57.0 su x86_64; non è compilato nella directory home dell'utente. Ricompilare il plugin con un aggiornamento dell'ABI del compositore.La sessione propaga la localizzazione UTF-8 selezionata per tutte e dieci le lingue ARGVUS, inclusi cinese, giapponese e coreano. La selezione del catalogo è gestita da `argvus i18n`; la disponibilità della localizzazione di sistema e il fallback dei font sono requisiti separati.

### Disposizione della tastiera

`argvus-keyboard-layout.service` → `argvus-control-panel`

> Disposizione della tastiera
>
> Passaggio a br

Le applicazioni avviate dai selettori mostrano il progresso nel selettore, senza schermata di caricamento della sessione. I modi preparano la posizione finale della barra prima del ricaricamento; i riavvii necessari sono raggruppati in una transazione systemd.

Gli Appunti sono attivi per impostazione predefinita e si aprono dal gruppo delle utilità della barra delle applicazioni. Per interrompere la registrazione di testo e immagini, deseleziona la voce in Control Center → Appearance → Taskbar → Icons → Optional modules e scegli Apply. L’icona scompare e la cronologia resta inaccessibile fino alla riattivazione. Le voci salvate vengono conservate.
