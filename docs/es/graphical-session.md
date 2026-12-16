---
title: Sesión gráfica
description: Inicie ARGVUS a través de un flujo de inicio de sesión gráfico.
---
El punto de entrada gráfico es `argvus session`. Configura el entorno de la sesión y delega en `argvus start`, que lo importa al administrador de usuarios, valida la configuración empaquetada o de usuario de Lua de Hyprland, aplica los ajustes de compatibilidad gráfica detectados, inicia Hyprland y espera la disponibilidad del compositor.

Los registros se escriben en `~/.local/state/argvus/session.log`. El greeter se ejecuta como su propio usuario antes del inicio de sesión, por lo que su salida previa al inicio se mantiene en `/run/argvus-greeter/session.log` y se añade a `session.log` cuando la sesión comienza. Verifica este archivo primero cuando una advertencia de inicio de Hyprland no aparezca en el registro de la sesión.

La sesión asegura que la variable de entorno del shell `PATH` esté configurada a un valor predeterminado sensato incluso cuando el administrador de inicio de sesión (como greetd con `source_profile=false`) no exporta uno. Esto garantiza que utilidades como `hyprland-dialog`, usadas por Hyprland al inicio, sean detectables por los procesos hijos.

Después de que Hyprland esté listo, `argvus sessionctl` inicia `argvus-session.target`. Este objetivo inicia la barra de tareas, el Panel de control, las notificaciones, el fondo de pantalla, la gestión de inactividad, el portapapeles, el agente SSH, el proveedor del Servicio Secreto y los servicios relacionados. El objetivo se alcanza cuando terminan sus unidades de preparación (`argvus-config`, `argvus-session-prepare`, `argvus-session-reload`); no espera a los servicios que quiere. Un solo indicador de carga permanece en pantalla desde la transferencia de inicio de sesión hasta que el fondo de pantalla y la barra de tareas estén en pantalla, contando las unidades que aún se están iniciando (como máximo 1.5 segundos más). Antes de lanzar Hyprland, `argvus-start` pone en cola la proyección de configuración (`argvus-config.service`), que luego se ejecuta durante el inicio del compositor, y solicita a la superficie de transferencia DRM del saludo que libere la pantalla (`/usr/lib/argvus/greeter/handoff --send release`); cuando esa superficie está activa, primero activa la sesión con `loginctl activate`, por lo que Hyprland nunca se inicia en un VT en segundo plano. El indicador de sesión luego indica a la superficie que elimine la superposición que ocultaba los primeros cuadros de Hyprland.

La barra de tareas y la telemetría son superficies independientes del proceso Quickshell que administra `argvus-shell.service`. Usa `argvus-taskbar.service` y `argvus-widget-telemetry.service` para controlar cada superficie. Cada inicio de `argvus-shell.service` también inicia estas superficies, así que vuelven cuando se reinicia el shell; un panel de telemetría desactivado permanece apagado. Un reinicio de `argvus-session.target` solo reinicia las unidades que están en ejecución: si falta la barra de tareas, ejecuta `systemctl --user start argvus-session.target`.

Después de que el escritorio está listo, la sesión ejecuta `argvus welcome --if-needed` para TTY, ARGVUS Greeter y otros gestores de inicio de sesión. Abre la página de bienvenida del Centro de Control integrado a menos que los registros de progreso por usuario `opened` indiquen finalización o desestimación. La primera renderización exitosa guarda `opened` en `${XDG_STATE_HOME:-$HOME/.local/state}/argvus/welcome/progress.json`, evitando que se vuelva a abrir en inicios de sesión posteriores. No depende de `/etc/skel`. Las cuentas existentes sin ese registro también reciben una apertura automática. Los fallos antes de la renderización permiten otro intento en el próximo inicio de sesión. `argvus welcome` manual sigue estando disponible.

`PATH` también obtiene `~/.local/bin` y `~/.cargo/bin` al frente cuando esos directorios existen, por lo que las herramientas instaladas allí son visibles para el compositor y los servicios. `EDITOR` y `VISUAL` se establecen en el editor de terminal predeterminado desde las aplicaciones predeterminadas del Centro de Control (`TERMINAL_EDITOR`), y se exportan al administrador de usuario de systemd, activación de D-Bus y Hyprland, por lo que las terminales y servicios iniciados desde la sesión los heredan. El agente SSH (`argvus-ssh-agent.service`, de `openssh`) escucha en `$XDG_RUNTIME_DIR/ssh-agent.socket` y publica `SSH_AUTH_SOCK` al administrador de usuario. Cuando el agente ARGVUS se inicia, reemplaza `SSH_AUTH_SOCK` en el administrador de usuario. Si otro agente como gnome-keyring o gcr debe poseer el socket, desactive la unidad ARGVUS con `systemctl --user mask argvus-ssh-agent.service`. Se detiene cuando Hyprland finaliza, por lo que estas superficies no permanecen como procesos huérfanos después de cerrar sesión.

El proveedor del Servicio Secreto es `argvus-secret-service.service`. Inicia el upstream `gnome-keyring-daemon.service` solo con el componente `secrets`, por lo que no proporciona claves SSH y `SSH_AUTH_SOCK` sigue siendo propiedad de `argvus-ssh-agent.service`. La unidad se omite cuando `gnome-keyring` no está instalado. El paquete declara `gnome-keyring` como una dependencia opcional, al igual que `argvus-taskbar-calendar`, que almacena allí sus contraseñas de CalDAV. ARGVUS no cambia PAM, por lo que el llavero no se desbloquea al iniciar sesión: la primera aplicación que lo usa solicita la contraseña del llavero, y la colección de inicio de sesión se crea entonces. Verifique el estado con `argvus sessionctl secret-service-status`, que informa como faltante, detenido, en ejecución, bloqueado o desbloqueado. Para permitir que KWallet o KeePassXC sean los propietarios del Servicio Secreto, desactive la unidad ARGVUS con `systemctl --user mask argvus-secret-service.service`; el proveedor se detiene cuando la sesión termina.

La sesión también importa sus variables de Wayland y del entorno de escritorio al gestor de usuario de systemd. Para inspeccionar o recargar una sesión en ejecución:

```sh
argvus sessionctl status
argvus sessionctl logs
argvus sessionctl reload
```

Para reiniciar el host de Quickshell y las superficies Taskbar y Telemetry, y después recargar Hyprland, ejecuta:

También reinicia el servicio de gestión de ventanas para cargar el código actualizado de `argvus` y conservar el registro de ventanas minimizadas.

```sh
systemctl --user restart argvus-refresh.service
```

`reload` aplica la generación que ya fue comprometida. Si un comando como `argvus config apply-theme`, `accent`, `set`/`patch` o un bloque de widget-telemetría solo proyectó el cambio, la recarga restaura a los consumidores afectados desde el manifiesto de proyección en lugar de proyectar nuevamente. Solo proyecta cuando no existe un plan pendiente, por ejemplo, al iniciar la sesión. Si no se modificó ninguna sección relevante en tiempo de ejecución, sale exitosamente sin recargar Hyprland ni reiniciar servicios. Cuando existen cambios, reaplica la integración de sesión y recarga solo el compositor y las superficies de escritorio afectadas. La pantalla de inicio cubre una recarga solo cuando recrea una superficie: un reinicio de una barra Taskbar (barra de tareas o Widget Telemetry) o del Panel de Control, o el plan de respaldo `full`. Cambios en tema, acento, efectos, fuentes, diseño de ventanas y fondo de pantalla se recargan en el lugar (`argvus config theme-runtime consumers` y `wallpaper`, `/reload` de Hyprland) sin ella. y una recarga sin nada que hacer no muestra nada. Las recargas repetidas se serializan y las secciones sin cambios no reinician sus consumidores. `apply-config` es un alias explícito para esta operación. Cuando se muestra, la pantalla de recarga es opaca mientras el trabajo está en progreso, por lo que el escritorio intermedio no se expone. No es un reemplazo para cerrar sesión cuando es necesario reiniciar el compositor o el entorno de inicio de sesión.

Si la proyección no puede completarse, la recarga se detiene antes de reiniciar las superficies del escritorio. Verifique `argvus sessionctl logs` y ejecute `argvus config validate` antes de intentarlo de nuevo; esto evita que una proyección de tema fallida deje Taskbar, notificaciones o el Panel de Control funcionando con una mezcla obsoleta de temas.

La integración de inicio de sesión predeterminada es greetd. Vea [Greeter](/docs/components/argvus-greeter/) y [solución de problemas de la sesión](/docs/user-guide/troubleshooting/session-startup/).

Para la propiedad del servicio y la secuencia de inicio, consulte [Runtime lifecycle](/docs/developer-guide/architecture/runtime-lifecycle/).

## Luz nocturna

`argvus-session` depende de `hyprsunset>=0.4.0` y arranca el servicio de usuario ascendente a través del objetivo de sesión, sin habilitar un segundo demonio. `argvus-night-light-init.service` aplica el estado guardado al entrar; el temporizador evalúa los horarios locales fijos cada minuto y después de cambios en el reloj/zona horaria. Con la programación desactivada, las comprobaciones periódicas dejan el estado manual sin cambios. El servicio ascendente sigue a `graphical-session.target` al cerrar sesión.

El paquete drop-in inicia Hyprsunset con `--identity` y el servicio local `XDG_CONFIG_HOME`/`XDG_CONFIG_DIRS` apuntando a `/usr/share/argvus/session/config/night-light`, cuya configuración no contiene perfiles nativos. Esto evita programadores en conflicto y el inicio en el valor predeterminado 6000 K en upstream. Se aplica también al servicio upstream fuera de ARGVUS mientras está instalado; los archivos personales de Hyprsunset se conservan. Las anulaciones del usuario en systemd pueden tener prioridad. Ninguna instalación de paquete escribe en HOME. Las preferencias están en `/displays/night_light`, las anulaciones en `$XDG_RUNTIME_DIR/argvus/night-light/`; vea `argvus config display night-light status`.

La sesión carga LANG del `$XDG_CONFIG_HOME/locale.conf` del usuario conectado (predeterminado `~/.config/locale.conf`) antes de importar el entorno. Esto se aplica a TTY y gestores de inicio de sesión gráficos. Si `ARGVUS_LANGUAGE` está definido allí, la sesión también define `LANGUAGE` a partir de él (el guion se convierte en guion bajo, así `pt-BR` da `pt_BR`), para que las aplicaciones gettext como Nautilus sigan el idioma de la interfaz de ARGVUS; sin él, `LANGUAGE` proviene del prefijo de LANG. Cuando cambian el idioma o la configuración regional en el Panel de control, se actualizan los entornos de activación y un Nautilus en ejecución se cierra, de modo que su próxima ventana se abre en el nuevo idioma. También se actualiza el Hyprland en ejecución, así que las aplicaciones abiertas desde el lanzador o un atajo de teclado usan el nuevo idioma. Las demás aplicaciones en ejecución necesitan un nuevo inicio de sesión. `/etc/locale.conf` no se modifica.

Sin un usuario válido `LANG`, la sesión se inicia en inglés incluso si la configuración regional del anfitrión es portugués. Usa `en_US.UTF-8` cuando se genera y `C.UTF-8` de otro modo, sin crear una configuración de usuario. La resolución de la configuración regional ocurre antes de la proyección de configuración y el inicio del escritorio. La sesión borra `LC_ALL` heredada y reemplaza las variables de idioma en los entornos de activación de systemd y D-Bus del usuario, incluyendo `LANGUAGE`. Se preservan las categorías regionales del mismo locale.conf. Se ignoran los archivos de idioma ARGVUS heredados.

La sesión lee la asignación personal de TZ de `$XDG_CONFIG_HOME/environment.d/20-timezone.conf` antes de iniciar Hyprland e importa esta información en los entornos del servicio de usuario y D-Bus. Valida los nombres de zoneinfo y nunca ejecuta el archivo. Un nuevo inicio de sesión aplica los cambios de zona horaria a las aplicaciones.

## Botones de ventana y barra de aplicaciones

La minimización utiliza el espacio de trabajo reservado `special:argvus-minimized`. No use ese espacio de trabajo manualmente. El proceso `argvus windows service` registra la identidad, el espacio de trabajo/monitor original, la geometría, el estado de pantalla completa/maximización y el estado de fijación en un registro de tiempo de ejecución específico de la instancia del compositor bajo `$XDG_RUNTIME_DIR/argvus`. Los registros sobreviven a un reinicio del servicio o recarga de configuración, pero no cruzan sesiones del compositor. Cerrar una ventana elimina su registro. Si un monitor desaparece, la restauración utiliza una salida disponible. Una barra de recuperación faltante o con fallo evita nuevas minimizaciones; la restauración fallida conserva el registro y la barra de recuperación.

La sesión posee `argvus-windows.service` y `argvus-window-bar.service`. Esta última mantiene su hijo de Quickshell inactivo en Tile. El plugin hyprbars se incluye con `argvus-hyprland`, construido para la ABI de Hyprland 0.57.0 en x86_64; no está compilado en el directorio personal del usuario. Reconstruya el plugin con una actualización de ABI del compositor.La sesión propaga la configuración regional UTF-8 seleccionada para los diez idiomas ARGVUS, incluyendo chino, japonés y coreano. La selección del catálogo es manejada por `argvus i18n`; la disponibilidad de la configuración regional del sistema y la sustitución de fuentes son requisitos separados.

### Distribución del teclado

`argvus-keyboard-layout.service` → `argvus-control-panel`

> Distribución del teclado
>
> Cambiado a br

Las aplicaciones iniciadas desde los selectores muestran el progreso en el selector, sin splash de sesión. Los modos preparan la posición final de la barra antes de recargar; los reinicios necesarios se agrupan en una transacción de systemd.

El Portapapeles está activado por defecto y se abre desde el grupo de utilidades de la barra de tareas. Para dejar de registrar texto e imágenes, desmarca la opción en Control Center → Appearance → Taskbar → Icons → Optional modules y selecciona Apply. El icono se oculta y el historial queda bloqueado hasta reactivar la opción. Se conservan las entradas guardadas.
