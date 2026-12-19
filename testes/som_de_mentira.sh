#!/bin/bash
# Um sistema de som só para testes, separado do PC: nada aqui toca nas caixas nem ouve o microfone.
# Roda trancado (bwrap): sem /dev (USB, placa de som, câmera) e sem falar com os serviços do sistema.
# uso: som_de_mentira.sh comando...
set -e
T=$(mktemp -d -p "$(dirname "$0")/../rascunho" som-XXXX); T=$(readlink -f "$T"); R=$(mktemp -d); chmod 700 "$R"
mkdir -p "$T/config/wireplumber/main.lua.d" "$T/config/wireplumber/bluetooth.lua.d" "$T/estado"
echo 'alsa_monitor.enabled = false; v4l2_monitor.enabled = false; libcamera_monitor.enabled = false' > "$T/config/wireplumber/main.lua.d/51-nada.lua"
echo 'bluez_monitor.enabled = false; bluez_midi_monitor.enabled = false' > "$T/config/wireplumber/bluetooth.lua.d/51-nada.lua"
export XDG_RUNTIME_DIR="$R" XDG_CONFIG_HOME="$T/config" XDG_STATE_HOME="$T/estado"
export GIO_USE_VFS=local GIO_USE_VOLUME_MONITOR=unix; unset PULSE_SERVER PIPEWIRE_REMOTE DBUS_SESSION_BUS_ADDRESS DISPLAY WAYLAND_DISPLAY
limpa() { rm -rf "$T" "$R"; }; trap limpa EXIT
bwrap --bind / / --dev /dev --tmpfs /run --bind "$R" "$R" --die-with-parent dbus-run-session -- bash -c '
  pipewire 2>/dev/null & A=$!; for i in $(seq 50); do [ -S "$XDG_RUNTIME_DIR/pipewire-0" ] && break; sleep 0.1; done
  wireplumber 2>/dev/null & B=$!; pipewire-pulse 2>/dev/null & C=$!
  for i in $(seq 80); do pactl info >/dev/null 2>&1 && break; sleep 0.1; done
  "$@"; r=$?; kill $C $B $A 2>/dev/null; exit $r' _ "$@"
