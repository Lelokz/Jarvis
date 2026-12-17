#!/usr/bin/env bash
# jarvis.sh — liga e desliga o Jarvis sem terminal.
#
#   ./jarvis.sh              liga o assistente (se já não estiver ligado) e abre a janela
#   ./jarvis.sh --desligar   desliga o assistente e fecha a janela
#   ./jarvis.sh --na-bandeja liga com a janela escondida (é o que roda ao ligar o PC)
#
# É o que os ícones "Jarvis" e "Desligar Jarvis" do menu chamam. O que o
# assistente imprimiria no terminal vai para logs/assistente-terminal.log.
cd "$(dirname "$(readlink -f "$0")")" || exit 1
PROJETO="$PWD"

ligado() { pgrep -f "$PROJETO/assistente.py" > /dev/null; }

# A ponte do WhatsApp (whatsapp-mcp), fora do projeto: o banco dela tem as
# conversas do Léo. Sobe e desce junto com o Jarvis.
PONTE_WHATS="$HOME/.local/share/jarvis/whatsapp-mcp/whatsapp-bridge"
ponte_ligada() { pgrep -f "^./whatsapp-bridge$" > /dev/null; }
# A ponte do número PRÓPRIO da NOVA (14/11/2026): a mesma ponte, cópia "ponte-nova"
# (outro nome: o pkill da do Léo não pega esta), no HD, porta 8081, arquivo à parte.
# Só sobe depois de pareada (o chip dela): antes disso, nada muda.
PONTE_NOVA="/mnt/cab1286d-6765-4c73-9c77-8d3119b4b644/Arquivo/NOVA - WhatsApp da NOVA (ponte)"
ponte_nova_ligada() { pgrep -f "^./ponte-nova$" > /dev/null; }

# A voz do JARVIS dublado (servidor_voz.py), na venv da voz, FORA do projeto:
# o modelo é pessoal (ESCOPO §4). Sem a pasta, o Jarvis fala com a Kokoro.
VOZ="$HOME/.local/share/jarvis/voz-jarvis"
voz_ligada() { pgrep -f "$PROJETO/servidor_voz.py" > /dev/null; }
# Motor "rvc" (out/2026): a Kokoro fala e o servidor_rvc.py, na venv do Applio
# (no HD, junto do treino), troca o timbre pelo do JARVIS.
APPLIO="/mnt/cab1286d-6765-4c73-9c77-8d3119b4b644/Arquivo/Jarvis - Treino da voz dublada/applio"
rvc_ligado() { pgrep -f "$PROJETO/servidor_rvc.py" > /dev/null; }
# A voz da Friday (servidor_friday.py, out/2026): a Emilia dublada (F5) na
# venv da voz; modelo pessoal, fora do projeto. Sem a pasta, ela fala com a
# Kokoro feminina.
# Onde estão as vozes dubladas (jarvis/vozes.py): a pasta do pacote que o
# instalador anotou, ou as pastas soltas de antes. Vazio = fala com a Kokoro.
eval "$(cd "$PROJETO" && .venv/bin/python -m jarvis.vozes --shell 2>/dev/null)"
# Os programas das vozes: os do instalador (um ambiente só) ou, no PC do Léo, os de antes.
VOZ_PY="${VOZ_PY:-$VOZ/venv/bin/python}"
APPLIO_PY="${APPLIO_PY:-$APPLIO/.venv/bin/python}"
friday_ligada() { pgrep -f "$PROJETO/servidor_friday.py" > /dev/null; }
# A voz da Capri (17/12/2026): no mesmo servidor da Friday; o modelo fica no HD.
VOZ_CAPRI="/mnt/cab1286d-6765-4c73-9c77-8d3119b4b644/Arquivo/NOVA - Voz da Capri"
FRIDAY_ON="$(sed -n '/^\[friday\]/,/^\[/s/^ligada *= *\(true\|false\).*/\1/p' config.toml | head -1)"
# A porta do celular (porta_remota.py): só em 127.0.0.1; o `tailscale serve`
# a leva para os aparelhos do Léo.
porta_ligada() { pgrep -f "$PROJETO/porta_remota.py" > /dev/null; }
REMOTO_ON="$(sed -n '/^\[remoto\]/,/^\[/s/^ligada *= *\(true\|false\).*/\1/p' config.toml | head -1)"
# O microfone sem eco (15/11/2026): um PipeWire à parte, só com o cancelamento de eco.
# Só com a marca sem-eco-ligado (ativado com o Léo no PC); sem ela, nada muda.
SEM_ECO_CONF="$PROJETO/sistema/nova-sem-eco.conf"
SEM_ECO_MARCA="$HOME/.local/share/jarvis/sem-eco-ligado"
sem_eco_ligado() { pgrep -f "pipewire -c $SEM_ECO_CONF" > /dev/null; }
MOTOR="$(sed -n 's/^motor *= *"\(.*\)".*/\1/p' config.toml | head -1)"

if [ "${1:-}" = "--desligar" ]; then
  # O assistente trata SIGTERM como ctrl+c: fecha o microfone, apaga o
  # socket e grava o resumo, em vez de morrer no meio.
  pkill -TERM -f "$PROJETO/assistente.py"
  pkill -TERM -f "^./whatsapp-bridge$"
  pkill -TERM -f "^./ponte-nova$"
  pkill -TERM -f "pipewire -c $SEM_ECO_CONF"
  pkill -TERM -f "$PROJETO/servidor_voz.py"
  pkill -TERM -f "$PROJETO/servidor_rvc.py"
  pkill -TERM -f "$PROJETO/servidor_friday.py"
  pkill -TERM -f "$PROJETO/porta_remota.py"
  pkill -f "$PROJETO/interface.py"
  pkill -f "python[0-9.]* -m jarvis[.]ajudante[.]cursor$"   # o cursor do Modo Ajudante (padrão exato: o solto matava outros comandos)
  # Até 20 s: ao desligar, o assistente resume a conversa em andamento para
  # o diário (uma chamada ao Claude).
  for _ in $(seq 40); do ligado || exit 0; sleep 0.5; done
  pkill -KILL -f "$PROJETO/assistente.py"   # não saiu em 20 s: à força
  exit 0
fi

# Só se já foi pareada alguma vez (tem o banco): num PC novo quem sobe a ponte
# é o Conectar de Ajustes → Conexões, para mostrar o QR (jarvis/conectar.py).
if [ -x "$PONTE_WHATS/whatsapp-bridge" ] && [ -f "$PONTE_WHATS/store/whatsapp.db" ] && ! ponte_ligada; then
  # umask 077: o que a ponte criar (banco, log) só o dono lê.
  ( cd "$PONTE_WHATS" && umask 077 && nohup ./whatsapp-bridge \
      >> "$HOME/.local/share/jarvis/whatsapp-bridge.log" 2>&1 & )
fi

# Antes da NOVA abrir o microfone: ela escolhe o sem eco se ele já existir.
if [ -f "$SEM_ECO_MARCA" ] && [ -f "$SEM_ECO_CONF" ] && ! sem_eco_ligado; then
  mkdir -p logs
  nohup pipewire -c "$SEM_ECO_CONF" >> "$PROJETO/logs/sem-eco.log" 2>&1 &
  sleep 1
fi

if [ -x "$PONTE_NOVA/ponte-nova" ] && [ -f "$PONTE_NOVA/store/whatsapp.db" ] && ! ponte_nova_ligada; then
  ( cd "$PONTE_NOVA" && umask 077 && NOVA_PORTA=8081 NOVA_ARQUIVO="$PONTE_NOVA/store/arquivo.db" \
      NOVA_LIGACOES=1 NOVA_PORTA_LIGACAO=8082 \
      nohup ./ponte-nova >> "$PONTE_NOVA/ponte-nova.log" 2>&1 & )
fi

if [ "$MOTOR" = "rvc" ] && [ -n "${VOZ_JARVIS:-}" ] && [ -f "$VOZ_JARVIS/rvc/jarvis-dublado.pth" ] && [ -x "$APPLIO_PY" ] \
    && ! rvc_ligado; then
  mkdir -p logs
  # De dentro da pasta do Applio: ele acha os modelos dele (rmvpe, contentvec) por ali.
  ( cd "$APPLIO" && PATH="$HOME/.local/share/lelokz-estudio/ffmpeg:$PATH" nohup "$APPLIO_PY" -u \
      "$PROJETO/servidor_rvc.py" --modelo "$VOZ_JARVIS/rvc/jarvis-dublado.pth" \
      --index "$VOZ_JARVIS/rvc/jarvis-dublado.index" >> "$PROJETO/logs/servidor-rvc.log" 2>&1 & )
fi

if [ "$MOTOR" = "f5" ] && [ -f "$VOZ/modelo/jarvis-dublado.safetensors" ] && ! voz_ligada; then
  mkdir -p logs
  # O ffmpeg estático do Estúdio no PATH: a biblioteca de áudio do F5 procura.
  PATH="$HOME/.local/share/lelokz-estudio/ffmpeg:$PATH" nohup "$VOZ/venv/bin/python" -u \
      "$PROJETO/servidor_voz.py" --modelo "$VOZ/modelo/jarvis-dublado.safetensors" \
      --ref "$VOZ/ref/bomdia-limpa.wav" --ref-texto "$(cat "$VOZ/ref/bomdia-limpa.txt")" \
      --nfe 32 --filtro "volume=-6dB,bass=g=4:f=150:w=0.8" \
      >> logs/servidor-voz.log 2>&1 &
fi

if [ "$FRIDAY_ON" = "true" ] && [ -n "${VOZ_FRIDAY:-}" ] && [ -f "$VOZ_FRIDAY/modelo/friday-emilia-v1.safetensors" ] \
    && [ -x "$VOZ_PY" ] && ! friday_ligada; then
  mkdir -p logs
  PATH="$HOME/.local/share/lelokz-estudio/ffmpeg:$PATH" nohup "$VOZ_PY" -u \
      "$PROJETO/servidor_friday.py" --pasta "$VOZ_FRIDAY" --modelo friday-emilia-v1 \
      --whisper "${WHISPER:-large-v3-turbo}" --capri-pasta "$VOZ_CAPRI" >> logs/servidor-friday.log 2>&1 &
fi

if ! ligado; then
  mkdir -p logs
  echo "=== $(date '+%F %T') ligando ===" >> logs/assistente-terminal.log
  # 15/12/2026: as bibliotecas com OpenMP (detector de fala, Whisper) deixavam linhas
  # girando à toa esperando trabalho (~1 núcleo inteiro com ela dormindo): agora dormem.
  OMP_WAIT_POLICY=PASSIVE nohup .venv/bin/python -u "$PROJETO/assistente.py" >> logs/assistente-terminal.log 2>&1 &
fi

if [ "$REMOTO_ON" = "true" ] && ! porta_ligada; then
  mkdir -p logs
  nohup .venv/bin/python -u "$PROJETO/porta_remota.py" >> logs/porta-remota.log 2>&1 &
fi

# A janela sobe na hora e mostra "esperando o Jarvis subir" enquanto o
# assistente carrega (~20 s). Se já estiver aberta, só vem para a frente.
exec .venv/bin/python "$PROJETO/interface.py" "$@"
