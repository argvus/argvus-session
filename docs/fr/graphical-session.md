---
title: Session graphique
description: Démarrez ARGVUS via un flux de connexion graphique.
---
Le point d'entrée graphique est `argvus session`. Il configure l'environnement de session et délègue à `argvus start`, qui l'importe dans le gestionnaire d'utilisateurs, valide la configuration Lua Hyprland empaquetée ou utilisateur, applique les réglages de compatibilité graphique détectés, lance Hyprland et attend la disponibilité du compositeur.

Les journaux sont écrits dans `~/.local/state/argvus/session.log`. L'écran de connexion fonctionne comme son propre utilisateur avant la connexion, donc sa sortie avant connexion est conservée dans `/run/argvus-greeter/session.log` et ajoutée à `session.log` lorsque la session commence. Vérifiez d'abord ce fichier lorsque un avertissement de démarrage de Hyprland n'apparaît pas dans le journal de session.

La session garantit que la variable d'environnement du shell `PATH` est définie sur une valeur par défaut raisonnable même lorsque le gestionnaire de connexion (tel que greetd avec `source_profile=false`) n'en exporte pas. Cela garantit que des utilitaires comme `hyprland-dialog`, utilisés par Hyprland au démarrage, sont trouvables par les processus enfants.

Une fois Hyprland prêt, `argvus sessionctl` démarre `argvus-session.target`. Cette cible lance la barre des tâches, le Panneau de configuration, les notifications, le fond d'écran, la gestion de l'inactivité, le presse-papiers, l'agent SSH, le fournisseur de services secrets et les services associés. La cible est atteinte une fois ses unités de préparation terminées (`argvus-config`, `argvus-session-prepare`, `argvus-session-reload`) ; elle n'attend pas les services qu'elle demande. Un seul indicateur de chargement reste à l'écran depuis la transmission de connexion jusqu'à ce que le fond d'écran et la barre des tâches soient affichés, en comptant les unités encore en cours de démarrage (au maximum 1,5 seconde supplémentaire). Avant de lancer Hyprland, `argvus-start` met en file d'attente la projection de configuration (`argvus-config.service`), qui s'exécute ensuite pendant le démarrage du compositeur, et demande à la surface de transmission DRM du greeter de libérer l'affichage (`/usr/lib/argvus/greeter/handoff --send release`) ; lorsque cette surface fonctionne, elle active d'abord la session avec `loginctl activate`, de sorte que Hyprland ne démarre jamais sur une VT en arrière-plan. L'indicateur de session indique ensuite à la surface de supprimer la superposition qui cachait les premières images de Hyprland.

La barre des tâches et la télémétrie sont des surfaces indépendantes du processus Quickshell géré par `argvus-shell.service`. Utilisez `argvus-taskbar.service` et `argvus-widget-telemetry.service` pour contrôler chaque surface. Chaque démarrage de `argvus-shell.service` démarre aussi ces surfaces, qui reviennent ainsi lorsque le shell est redémarré ; un panneau de télémétrie désactivé reste éteint. Un redémarrage de `argvus-session.target` ne redémarre que les unités en cours d'exécution : si la barre des tâches manque, exécutez `systemctl --user start argvus-session.target`.

Après que le bureau est prêt, la session exécute `argvus welcome --if-needed` pour TTY, ARGVUS Greeter et autres gestionnaires de connexion. Elle ouvre la page de bienvenue du Centre de Contrôle intégré sauf si les enregistrements de progression par utilisateur `opened` indiquent l'achèvement ou le rejet. Le premier rendu réussi enregistre `opened` dans `${XDG_STATE_HOME:-$HOME/.local/state}/argvus/welcome/progress.json`, empêchant la réouverture lors des connexions ultérieures. Cela ne dépend pas de `/etc/skel`. Les comptes existants sans cet enregistrement bénéficient également d'une ouverture automatique. Les échecs avant le rendu permettent une nouvelle tentative lors de la prochaine connexion. Le `argvus welcome` manuel reste disponible.

`PATH` obtient également `~/.local/bin` et `~/.cargo/bin` au début lorsque ces répertoires existent, de sorte que les outils installés là-bas sont visibles par le compositeur et les services. `EDITOR` et `VISUAL` sont définis sur l'éditeur de terminal par défaut des applications par défaut du Centre de Contrôle (`TERMINAL_EDITOR`), et ils sont exportés vers le gestionnaire utilisateur systemd, l'activation D-Bus et Hyprland, de sorte que les terminaux et les services lancés depuis la session les héritent. L'agent SSH (`argvus-ssh-agent.service`, provenant de `openssh`) écoute sur `$XDG_RUNTIME_DIR/ssh-agent.socket` et publie `SSH_AUTH_SOCK` au gestionnaire utilisateur. Lorsque l'agent ARGVUS démarre, il remplace `SSH_AUTH_SOCK` dans le gestionnaire utilisateur. Si un autre agent tel que gnome-keyring ou gcr doit posséder le socket, désactivez l'unité ARGVUS avec `systemctl --user mask argvus-ssh-agent.service`. Il est arrêté lorsque Hyprland se termine, de sorte que ces surfaces ne restent pas comme processus orphelins après la déconnexion.

Le fournisseur de Secret Service est `argvus-secret-service.service`. Il démarre l'upstream `gnome-keyring-daemon.service` uniquement avec le composant `secrets`, donc il ne sert pas de clés SSH et `SSH_AUTH_SOCK` reste la propriété de `argvus-ssh-agent.service`. L'unité est ignorée lorsque `gnome-keyring` n'est pas installé. Le paquet déclare `gnome-keyring` comme une dépendance optionnelle, tout comme `argvus-taskbar-calendar`, qui y stocke ses mots de passe CalDAV. ARGVUS ne modifie pas PAM, donc le porte-clés n'est pas déverrouillé à la connexion : la première application qui l'utilise demande le mot de passe du porte-clés, et la collection de connexion est créée à ce moment. Vérifiez l'état avec `argvus sessionctl secret-service-status`, qui signale manquant, arrêté, en cours d'exécution, verrouillé ou déverrouillé. Pour laisser KWallet ou KeePassXC posséder le Secret Service à la place, désactivez l'unité ARGVUS avec `systemctl --user mask argvus-secret-service.service` ; le fournisseur est arrêté lorsque la session se termine.

La session importe également ses variables Wayland et de l'environnement de bureau dans le gestionnaire utilisateur systemd. Pour inspecter ou recharger une session en cours :

```sh
argvus sessionctl status
argvus sessionctl logs
argvus sessionctl reload
```

Pour redémarrer l’hôte Quickshell et les surfaces Taskbar et Telemetry, puis recharger Hyprland, exécutez :

Le service de gestion des fenêtres est également redémarré afin de charger le code mis à jour du paquet `argvus` tout en conservant le registre des fenêtres réduites.

```sh
systemctl --user restart argvus-refresh.service
```

`reload` applique la génération qui avait déjà été validée. Si une commande telle que `argvus config apply-theme`, `accent`, `set`/`patch` ou un bloc de télémétrie de widget venait juste de projeter le changement, le rechargement restaure les consommateurs affectés à partir du manifeste de projection au lieu de projeter à nouveau. Il ne projette que lorsqu'aucun plan en attente n'existe, par exemple au démarrage de la session. Si aucune section pertinente à l'exécution n'a changé, il se termine avec succès sans recharger Hyprland ni redémarrer les services. Lorsque des changements existent, il réapplique l'intégration de la session et recharge uniquement le compositeur et les surfaces de bureau affectés. L'écran de démarrage couvre un rechargement seulement lorsqu'il recrée une surface : un redémarrage d'une barre Taskbar (barre des tâches ou télémétrie de widget) ou du panneau de contrôle, ou le plan de secours `full`. Les changements de thème, d'accent, d'effets, de polices, de disposition des fenêtres et de fond d'écran se rechargent sur place (`argvus config theme-runtime consumers` et `wallpaper`, `/reload` de Hyprland) sans cela. et un rechargement sans rien à faire ne montre rien. Les rechargements répétés sont sérialisés et les sections inchangées ne redémarrent pas leurs consommateurs. `apply-config` est un alias explicite pour cette opération. Lorsqu'il est affiché, l'écran de rechargement est opaque pendant que le travail est en cours, donc le bureau intermédiaire n'est pas exposé. Ce n'est pas un remplacement de la déconnexion lorsque le compositeur ou l'environnement de connexion doit être redémarré.

Si la projection ne peut pas être complétée, le rechargement s'arrête avant de redémarrer les surfaces du bureau. Vérifiez `argvus sessionctl logs` et exécutez `argvus config validate` avant de réessayer ; cela empêche qu'une projection de thème échouée laisse Taskbar, les notifications ou le panneau de contrôle fonctionner avec un mélange obsolète de thèmes.

L'intégration par défaut de la connexion est greetd. Voir [Greeter](/docs/components/argvus-greeter/) et [dépannage de session](/docs/user-guide/troubleshooting/session-startup/).

Pour la propriété du service et la séquence de démarrage, voir [Cycle de vie d’exécution](/docs/developer-guide/architecture/runtime-lifecycle/).

## Veilleuse

`argvus-session` dépend de `hyprsunset>=0.4.0` et démarre le service utilisateur en amont via la cible de session, sans activer un second démon. `argvus-night-light-init.service` applique l’état enregistré à l’entrée ; le minuteur évalue les calendriers locaux fixes chaque minute et après les changements d’horloge/de fuseau horaire. Avec la planification désactivée, les vérifications périodiques laissent l’état manuel inchangé. Le service en amont suit `graphical-session.target` lors de la déconnexion.

Le drop-in empaqueté démarre Hyprsunset avec `--identity` et service-local `XDG_CONFIG_HOME`/`XDG_CONFIG_DIRS` pointant vers `/usr/share/argvus/session/config/night-light`, dont la configuration ne contient pas de profils natifs. Cela évite des planificateurs concurrents et le démarrage à la valeur par défaut amont de 6000 K. Cela s'applique également au service amont en dehors de ARGVUS tant qu'il est installé ; les fichiers personnels Hyprsunset sont conservés. Les surcharges systemd de l'utilisateur peuvent prévaloir. Aucun paquet installé n'écrit dans HOME. Les préférences se trouvent dans `/displays/night_light`, les surcharges dans `$XDG_RUNTIME_DIR/argvus/night-light/` ; voir `argvus config display night-light status`.

La session charge LANG depuis le `$XDG_CONFIG_HOME/locale.conf` de l'utilisateur connecté (par défaut `~/.config/locale.conf`) avant d'importer l'environnement. Cela s'applique aux gestionnaires de connexion TTY et graphiques. Si `ARGVUS_LANGUAGE` y est défini, la session définit aussi `LANGUAGE` à partir de cette valeur (le trait d'union devient un tiret bas, donc `pt-BR` donne `pt_BR`), afin que les applications gettext comme Nautilus suivent la langue de l'interface ARGVUS ; sans cette valeur, `LANGUAGE` provient du préfixe de LANG. Quand la langue ou la locale régionale change dans le Panneau de configuration, les environnements d'activation sont mis à jour et un Nautilus en cours d'exécution est fermé, si bien que sa prochaine fenêtre s'ouvre dans la nouvelle langue. Hyprland en cours d'exécution est aussi mis à jour : les applications ouvertes depuis le lanceur ou un raccourci clavier utilisent la nouvelle langue. Les autres applications en cours doivent être relancées par une nouvelle connexion. `/etc/locale.conf` n'est pas modifié.

Sans un utilisateur valide `LANG`, la session démarre en anglais même si la locale de l'hôte est le portugais. Elle utilise `en_US.UTF-8` lorsqu'elle est générée et `C.UTF-8` sinon, sans créer de configuration utilisateur. La résolution de la locale se produit avant la projection de la configuration et le démarrage du bureau. La session efface `LC_ALL` hérité et remplace les variables de langue dans les environnements d'activation utilisateur systemd et D-Bus, y compris `LANGUAGE`. Les catégories régionales du même locale.conf sont conservées. Les fichiers de langue ARGVUS hérités sont ignorés.

La session lit l'affectation personnelle de TZ depuis `$XDG_CONFIG_HOME/environment.d/20-timezone.conf` avant de démarrer Hyprland et l'importe dans les environnements de service utilisateur et D-Bus. Il valide les noms de zoneinfo et n'exécute jamais le fichier. Une nouvelle connexion applique les changements de fuseau horaire aux applications.

## Boutons de fenêtre et barre d'applications

La minimisation utilise l’espace de travail réservé `special:argvus-minimized`. N’utilisez pas cet espace de travail manuellement. Le processus `argvus windows service` enregistre l’identité, l’espace de travail/moniteur d’origine, la géométrie, l’état plein écran/maximisé et l’état d’épinglage dans un registre d’exécution spécifique à l’instance du compositeur sous `$XDG_RUNTIME_DIR/argvus`. Les enregistrements survivent à un redémarrage du service ou à un rechargement de configuration, mais ne traversent pas les sessions de compositeur. La fermeture d’une fenêtre supprime son enregistrement. Si un moniteur disparaît, la restauration utilise une sortie disponible. Une barre de récupération manquante ou défaillante empêche de nouvelles minimisations ; une restauration échouée conserve l’enregistrement et la barre de récupération.

La session possède `argvus-windows.service` et `argvus-window-bar.service`. Ce dernier maintient son enfant Quickshell inactif dans Tile. Le plugin hyprbars est intégré par `argvus-hyprland`, construit pour l’ABI Hyprland 0.57.0 sur x86_64 ; il n’est pas compilé dans le répertoire personnel de l’utilisateur. Reconstruisez le plugin avec une mise à jour de l’ABI du compositeur.La session propage la locale UTF-8 sélectionnée pour les dix langues ARGVUS, y compris le chinois, le japonais et le coréen. La sélection du catalogue est gérée par `argvus i18n` ; la disponibilité de la locale système et le retour de police sont des exigences distinctes.

### Disposition du clavier

`argvus-keyboard-layout.service` → `argvus-control-panel`

> Disposition du clavier
>
> Passage à br

Les applications lancées depuis les sélecteurs affichent leur progression dans le sélecteur, sans écran de chargement de session. Les modes préparent la position finale de la barre avant le rechargement ; les redémarrages nécessaires sont regroupés dans une transaction systemd.

Le Presse-papiers est activé par défaut et s’ouvre depuis le groupe des utilitaires de la barre des tâches. Pour arrêter la capture de texte et d’images, décochez cette option dans Control Center → Appearance → Taskbar → Icons → Optional modules, puis sélectionnez Apply. L’icône disparaît et l’historique reste inaccessible jusqu’à la réactivation. Les entrées enregistrées sont conservées.
