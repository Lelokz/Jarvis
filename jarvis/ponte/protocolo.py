"""O protocolo da ponte — o vocabulário que atravessa o socket.

**Este arquivo é a especificação.** A interface é o primeiro cliente a falar
isto, e o celular vai herdar o mesmo vocabulário mesmo trocando o transporte.
Mudou um evento, muda aqui e sobe a VERSAO.

Transporte: JSON Lines sobre socket unix — um objeto por linha, UTF-8. O mesmo
formato dos logs, então as mesmas ferramentas leem os dois.

ASSISTENTE -> CLIENTES
    {"ev":"sessao", "v":2, "nome":"Jarvis", "log":"<caminho do .jsonl>", "id": 3}
        Só em resposta ao "ola". O log é de onde a interface lê o histórico.
        `id` (v2) é o número deste cliente nesta sessão (o "para" da "voz").
    {"ev":"estado", "estado":"dormindo|ouvindo|escutando|pensando|falando"}
        Só quando MUDA. O último é reenviado a quem acabou de dizer "ola".
    {"ev":"nivel", "v":0.42}
        Volume do microfone, 0 a 1 em escala de dB. ~15 por segundo (um a cada
        dois blocos de 32 ms do Silero), só acordado e só com cliente
        conectado. Descartável: é o primeiro a sair quando a fila enche.
    {"ev":"fala_trecho", "texto":"Claro, chefinho!", "dur": 1.84}
        (12/11/2026) Uma frase da fala dela COMEÇANDO a tocar no PC, com a duração.
        A barra do Modo Ajudante revela a legenda no tempo dela.
    {"ev":"ajudante", "ligado": true}
        (12/11/2026) O Modo Ajudante ligou/desligou: a janela vira a barrinha.
    {"ev":"ajudante_pausa", "pausado": true}
    {"ev":"palco", "acao":"mostrar|fechar", "id":"...", "onde":"...", "qml":"...", "chave":"...", "chat":"<jid do pop-up do WhatsApp>"}
      {"pedir":"whats_escrever", "chat":"<jid>", "texto":"..."}  (o Léo escreveu no pop-up)
      (o palco do Ajudante, 13/11/2026; a janela responde {"pedir":"palco_resultado", "chave", "erro"})
        A pausa do Modo Ajudante ligou/desligou (a barra mostra "Pausado").
    {"ev":"capri_mira", "x": 812, "y": 440, "acao": "clicar|clicar_duplo|clicar_direito|apontar"}
    {"ev":"capri_lugar", "onde": "janela|esquerda|direita|meio|mouse|chao|livre", "janela": "brave", "modo": "sentada|empe|"}
        (14/12/2026) A Capri vai mexer ali com o cursor dela: a companheira se
        teletransporta pra perto (coordenadas da tela de verdade).
    {"ev":"fala_nivel", "v":0.31}
        O volume da voz dela tocando no PC, a cada 0,1 s. Descartável.
    {"ev":"voce_disse", "texto":"abre o loft", "origem":"voz|texto"}
    {"ev":"jarvis_disse", "texto":"Abri o Loft.", "acao":"abrir:loft"|null,
     "perguntando":false, "opcoes":["Apagar", "Deixar"]}
        `opcoes` (v3, só numa pergunta que tem opções): a janela mostra como
        botões; clicar manda o texto da opção como um "falar".
    {"ev":"aviso", "situacao":"ok|limite|offline", "volta_em": 1791706200|null,
     "uso_5h": 0.21|null}
        O estado do cérebro de nuvem (Claude). Só quando muda; o último é
        reenviado a quem acabou de dizer "ola". `volta_em` é quando o limite
        da assinatura volta, no relógio do assistente.
    {"ev":"mostrar", "titulo":"..."|"", "texto":"<markdown>"}
        O que o Claude mandou para a JANELA, sem voz: código, lista, passos,
        o pedido de permissão por extenso. Entra no histórico (quem "painel").
    {"ev":"atividade", "texto":"Bash — olhando a pasta lixo"}
        A ferramenta que o Claude está usando agora. Descartável e fora do
        histórico: é o "o que ele está fazendo", não o que ele disse.
    {"ev":"voz", "para": 3, "taxa": 40000, "pcm": "<base64 de PCM int16 mono>"}
    {"ev":"voz", "para": 3, "fim": true}
        A voz da resposta, pedaço por pedaço, **só para o cliente que pediu**
        (o `id` dele, no "sessao") e só se ele disse "voz": true no "ola". É
        como o celular fala: o pedido veio dele, a resposta sai nele, e a
        caixa de som do PC fica quieta. Fora do histórico.
    {"ev":"erro", "motivo":"..."}
        Só para o cliente que mandou o pedido inválido.
    {"ev":"historico", "falas":[
        {"quem":"voce",   "texto":"...", "origem":"voz|texto", "quando": 1758731040.2},
        {"quem":"jarvis", "texto":"...", "acao":"abrir:loft"|null,
         "perguntando": false, "quando": 1758731041.0},
        {"quem":"painel", "titulo":"...", "texto":"<markdown>", "quando": ...}]}
        Resposta ao "ola" que pediu histórico, entregue logo depois de `sessao`
        e `estado`. Em ordem, do mais antigo para o mais novo.

        **O número pedido pode não ser o número entregue.** O assistente guarda
        as últimas MAX_HISTORICO falas da sessão; pediu mais do que ele tem,
        recebe o que ele tem. Nunca promete o que não pode cumprir.

        `quando` é o relógio do ASSISTENTE, em segundos desde a época — os
        eventos ao vivo não têm carimbo, porque para eles "agora" é a chegada.

    {"ev":"memoria", "fatos": ["..."], "conversas": [{"quando":"sáb 11/10 02:31",
     "tema":"...", "resumo":"..."}], "texto": "<o CLAUDE.md inteiro>"}
        Só para quem pediu "memoria". O que o Jarvis sabe do Léo e o diário
        de conversas, mais novo primeiro. `texto` (v3): o arquivo inteiro,
        em markdown, para a página de memória da janela.

    (v3, a janela grande; o celular ignora todos estes)
    {"ev":"cerebro", "modelo":"auto|haiku|sonnet|opus|local",
     "esforco":"low|medium|high|xhigh|max", "persona":"jarvis|friday",
     "cor_persona":"#rrggbb", "local":true|false, "local_nome":"Gemma 4 12b", "jogo":"Roblox"}
        O que está escolhido. Reenviado a quem diz "ola" e a cada mudança
        (também quando um "hey Friday"/"hey Jarvis" troca a persona).
        `local` (nov/2026): o Ollama responde e tem o modelo local; só então
        a janela e o app mostram a opção "Local (<local_nome>)"
        `jogo` (08/11/2026): o nome do jogo aberto ("" = não está jogando);
        a janela mostra "Modo jogo · <jogo>" embaixo do estado
        `gravando` (08/11/2026): o OBS está gravando (e não pausado); o Jarvis
        não fala e a janela mostra "Gravando · fico quieto"
    {"ev":"som", "saidas":[{"id","nome"}], "entradas":[...],
     "padrao_saida":"<nome>", "padrao_entrada":"<nome>",
     "saida":"<id ou ''>", "entrada":"<id ou ''>"}
        Os aparelhos de som do PC (os Ajustes da janela, beta 0.6.0).
    {"ev":"aprovacao", "id":"<hex>", "quem":"...", "pedido":"..."}
        Alguém do grupo da família pediu algo que precisa do dono: o app
        pergunta Sim/Não e responde em POST /aprovacao (com a chave).
    {"ev":"notificacao"}
        Tem notificação nova em /novidades: o app busca na hora.
    {"ev":"desbloqueio", "id":"<hex>", "expira_em":<época>}
        Pediram para desbloquear o PC: o app pergunta "Desbloquear o PC?" e
        responde na porta remota (POST /desbloqueio, com a chave).
    {"ev":"ajustes", "volume_voz":0-100, "reconhece_voz":bool,
     "nome":"<como chamar quem usa>", "pc":"<nome do computador>",
     "conexoes":[{"id":"whatsapp", "estado":"conectado|pronto|desligado", "detalhe":"..."}]}
        O volume da voz no PC (beta 0.6.5); se tem o perfil da voz do dono; o
        estado de cada conexão, para a aba Conexões (jarvis/conexoes.py, beta 0.17.0).
    {"ev":"conversa_atual", "id":"<uuid>", "falas":[...]}
        A conversa do Jarvis mudou (ligou, "nova", "continuar"): o id da
        sessão do Claude Code e as falas dela (vazio na nova). O histórico
        da ponte passa a ser este. Reenviado a quem diz "ola", só o id.
    {"ev":"uso", "cinco_horas":{"uso":0.56, "volta_em":1792643400},
     "semana":{"uso":0.76, "volta_em":1792807200}}
        O uso da assinatura (0 a 1) e quando cada janela renova. Só quando
        muda (chega com as respostas do Claude); reenviado a quem diz "ola".
    {"ev":"escrevendo", "bloco": 3, "delta": "um pedaço"}
    {"ev":"escrevendo", "fim": true, "descartar": false}
        (beta 0.5) O texto da resposta enquanto ele escreve, em pedaços; o
        texto inteiro chega depois, como sempre (jarvis_disse / mostrar), e
        substitui. `fim`: acabou o turno (o que sobrou vira texto normal; com
        `descartar`, some: o rápido passou o pedido para o Opus). Fora do
        histórico; só para quem não é corpo (a janela).
    {"ev":"conversas", "lista":[{"id", "titulo", "quando", "criada", "origem"}]}
        Só para quem pediu "conversas". Mais nova primeiro.
    {"ev":"conversa", "id":"<uuid>", "falas":[...]}
        Só para quem pediu "abrir": uma conversa qualquer, só para ler.

CLIENTES -> ASSISTENTE
    {"pedir":"ola", "quem":"interface", "historico": 80, "voz": false}
        `historico` é opcional e vale 0 quando ausente: quantas falas anteriores
        o cliente quer receber ao conectar. `voz` (v2, opcional): true = este
        cliente é um "corpo" (o celular): o que ele pedir é respondido NELE,
        com os eventos "voz", sem acordar nem falar no PC. O "sessao" de
        resposta traz o `id` do cliente. `janela` (v3, opcional): um corpo
        que TAMBÉM mostra a janela nova (o app do celular, beta 0.6) e quer
        os eventos dela (`conversa_atual`, `escrevendo`, `uso`); o relógio
        não manda e não recebe.

    {"pedir":"memoria"}
        Pede a memória (fatos e diário). Resposta: o evento "memoria".

    (v3) {"pedir":"conversas"}            -> "conversas"
         {"pedir":"abrir", "id":"<uuid>"} -> "conversa" (só para ler)
         {"pedir":"nova"}                 -> chat novo ("conversa_atual" para todos)
         {"pedir":"continuar", "id":"..."} -> o Jarvis volta para essa conversa
         {"pedir":"cerebro", "modelo":"...", "esforco":"...", "persona":"jarvis|friday"}
             (um, dois ou os três)
         {"pedir":"parar"}                -> interrompe a tarefa (o botão Parar)
         {"pedir":"pausar"}               -> pausa/continua sem cancelar (o ❚❚ do Modo Ajudante)
         {"pedir":"fechar_barra"}         -> o ✕ da barra do Modo Voz: para tudo e ela dorme (14/11)
         {"pedir":"capri_apareceu"}       -> a Capri grandona já está acenando: o "oi" pode sair (16/12)
         {"pedir":"sair_ajudante"}        -> a janela abriu (ou o ✕ da barra): sai do Modo Voz
         {"pedir":"entrar_ajudante"}      -> a janela sumiu (minimizou/bandeja): entra no Modo Voz
         {"pedir":"renomear", "id":"...", "titulo":"..."} -> "conversas"
         {"pedir":"apagar", "id":"..."}   -> manda para a lixeira; "conversas"
         {"pedir":"fixar", "id":"...", "fixar":bool} -> no topo da lista; "conversas"
         {"pedir":"som"}                  -> "som" (a lista de aparelhos)
         {"pedir":"som", "saida":"<id>", "entrada":"<id>"} (um ou os dois;
             "" = o padrão do sistema) -> troca e manda "som" para todos
         {"pedir":"ajustes", "volume_voz":0-100}
             (um ou os dois; sem nada, só pede) -> "ajustes" para todos
    (as Memórias, 25/10/2026; janela e app)
         {"pedir":"memorias"}             -> {"ev":"memorias", "lista":[{"id","titulo","tipo","atualizado"}]}
         {"pedir":"ler_memoria", "id":"jarvis|recados|grupo:<id>|pessoa:<nome>"}
             -> {"ev":"memoria_aberta", "id","titulo","texto","versao"}
         {"pedir":"salvar_memoria", "id":"...", "texto":"...", "versao":"<a que abriu>"}
             -> {"ev":"memoria_salva", "id","ok","conflito","texto","versao"}
             (conflito: o Jarvis mudou o arquivo enquanto o Léo editava; nada
             é sobrescrito, e vem o texto atual)
        A conversa de AGORA não pode ser apagada (erro): o Jarvis está nela.
        "nova" e "continuar" com o Jarvis no meio de uma tarefa voltam
        {"ev":"erro"} para quem pediu.

    {"pedir":"falar", "texto":"abre o loft"}
        Atendido como se tivesse sido falado: acorda mesmo dormindo e a resposta
        sai na voz (decisão do Léo, Etapa 6). De um cliente com "voz": true, a
        voz sai nele.

    {"pedir":"ouvir", "arquivo":"<PASTA_AUDIO>/<nome>.pcm"}
        (v2) Uma fala gravada no celular: PCM int16 mono a 16 kHz, num arquivo
        dentro de `pasta_audio()` (quem escreve é a porta remota, no mesmo PC;
        áudio não cabe numa linha). O assistente transcreve, apaga o arquivo e
        atende como o "falar". Arquivo fora da pasta é recusado.

    "anexos": ["<pasta_recebidos()>/..."]
        (v2, opcional no "falar" e no "ouvir") Fotos, vídeos e arquivos que o
        Léo mandou do celular junto com o pedido; a porta remota já os gravou
        em `pasta_recebidos()`. O Claude recebe os caminhos e abre (imagem com
        o Read; vídeo tirando quadros). Até MAX_ANEXOS; fora da pasta, recusa.

    "mudo": true
        (v2, opcional no "falar" e no "ouvir") O celular está no mudo: a
        resposta vai só em texto, e a voz nem é gerada (mais rápido).

    "so_dono": true
        (opcional no "ouvir", 07/12/2026) A conversa contínua do celular: só
        vira mensagem se a voz for a do dono. A resposta da conferência vai só
        pra quem pediu: {"ev":"voz", "para":id, "fim":true, "minha":bool}.

    "fluxo": true
        (opcional no "ola", 07/12/2026) O app que toca a voz frase por frase,
        com o texto chegando em pedaços. Quando a resposta inteira acabou:
        {"ev":"voz", "para":id, "fim":true, "acabou":true, "calado":bool,
        "dormir":bool}.

**O "ola" é obrigatório antes de qualquer evento.** Quem não se apresentou não
recebe difusão. Não é cerimônia: é o que garante que tudo o que chega depois do
histórico seja novo, sem um evento ao vivo escapar pela brecha entre conectar e
pedir — e o cliente de celular vai depender disso do mesmo jeito.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

VERSAO = 3

# O que sai do assistente para os clientes. O resto que o Ciclo emite
# (acordou, dormiu, janela, tempos...) é para o terminal e fica em casa.
PUBLICOS = frozenset({"sessao", "estado", "nivel", "fala_trecho", "fala_nivel", "ajudante", "ajudante_pausa", "palco", "voce_disse", "jarvis_disse", "aviso",
                      "mostrar", "atividade", "voz", "cerebro", "conversa_atual", "uso",
                      "escrevendo", "som", "ajustes", "desbloqueio",
                      "aprovacao", "notificacao", "projetos", "mudancas",
                      # O modo code refeito (etapa 3 do tchan, 11/11/2026).
                      "alteracoes", "desfeito", "terminal", "plano", "contexto",
                      # A Capri companheira (14/12/2026): o corpo vai pra perto do clique dela.
                      "capri_mira", "capri_lugar"})
# 14/11/2026: o que é DA CONVERSA vai só pro lado dela (PC ou celular), nunca pros dois.
# Sem "lado" no evento, é do PC (a janela e a barra).
DA_CONVERSA = frozenset({"estado", "nivel", "fala_trecho", "fala_nivel", "ajudante", "ajudante_pausa",
                         "palco", "voce_disse", "jarvis_disse", "mostrar", "atividade",
                         "conversa_atual", "escrevendo", "capri_mira", "capri_lugar"})
ESTADOS = ("dormindo", "ouvindo", "escutando", "pensando", "falando")
PEDIDOS = frozenset({"ola", "falar", "memoria", "ouvir",
                     "conversas", "abrir", "nova", "continuar", "cerebro", "parar", "pausar", "sair_ajudante", "entrar_ajudante", "fechar_barra", "capri_apareceu", "palco_resultado", "whats_escrever",
                     "renomear", "apagar", "som", "ajustes", "fixar",
                     "memorias", "ler_memoria", "salvar_memoria", "conexao",
                     "projetos", "code", "mudancas", "git", "novo_projeto",
                     "repetir", "avaliar", "desfazer", "desfazer_git",
                     "estatisticas", "foco",
                     "agendados", "apagar_recado", "novo_agendado", "feitos"})

# Uma linha maior que isto sem quebra é um cliente com defeito, não um pedido.
MAX_LINHA = 64 * 1024
# Comando digitado. Na janela grande (out/2026) dá para colar um texto inteiro.
MAX_TEXTO = 8000
# Teto do histórico que o assistente guarda e que um cliente pode pedir. É o
# alcance de UMA sessão, que foi a decisão do Léo na passada 2.
MAX_HISTORICO = 200
# Anexos num pedido só (fotos, vídeos, arquivos do celular).
MAX_ANEXOS = 10


class ErroDeProtocolo(ValueError):
    """Pedido que não segue o protocolo. A mensagem vai de volta ao cliente."""


def codificar(objeto: dict[str, Any]) -> bytes:
    return (
        json.dumps(objeto, ensure_ascii=False, separators=(",", ":")) + "\n"
    ).encode("utf-8")


def ler_pedido(linha: bytes) -> tuple[str, dict[str, Any]]:
    try:
        objeto = json.loads(linha.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise ErroDeProtocolo(f"não é JSON válido ({e.__class__.__name__})") from None
    if not isinstance(objeto, dict):
        raise ErroDeProtocolo("o pedido tem que ser um objeto JSON")

    tipo = objeto.get("pedir")
    if tipo not in PEDIDOS:
        raise ErroDeProtocolo(f"pedido desconhecido: {tipo!r}")

    if tipo == "falar":
        texto = objeto.get("texto")
        if not isinstance(texto, str) or not texto.strip():
            raise ErroDeProtocolo("'falar' sem texto")
        # Espaços repetidos saem; as quebras de linha ficam (texto colado).
        texto = "\n".join(" ".join(l.split()) for l in texto.strip().splitlines()).strip()
        if len(texto) > MAX_TEXTO:
            raise ErroDeProtocolo(f"texto com mais de {MAX_TEXTO} caracteres")
        return tipo, {"texto": texto, "anexos": _anexos(objeto), "mudo": _mudo(objeto)}

    if tipo == "whats_escrever":
        chat, texto = objeto.get("chat"), objeto.get("texto")
        if not isinstance(chat, str) or not re.fullmatch(r"[\w.:-]+@(s\.whatsapp\.net|lid|g\.us)", chat) \
                or not isinstance(texto, str) or not texto.strip() or len(texto) > 4000:
            raise ErroDeProtocolo("'whats_escrever' sem conversa ou texto")
        return tipo, {"chat": chat, "texto": texto.strip()}
    if tipo == "palco_resultado":
        chave, erro = objeto.get("chave"), objeto.get("erro", "")
        if not isinstance(chave, str) or not chave or len(chave) > 64 or not isinstance(erro, str):
            raise ErroDeProtocolo("'palco_resultado' sem chave")
        return tipo, {"chave": chave, "erro": erro[:4000]}
    if tipo in ("memoria", "conversas", "nova", "parar", "pausar", "sair_ajudante", "entrar_ajudante", "fechar_barra", "capri_apareceu", "memorias", "projetos", "estatisticas", "agendados", "feitos"):
        return tipo, {}

    # O modo code (10/11/2026): entrar num projeto ("" = sair), ver as mudanças
    # dele e os botões Commit/Push (que viram pedido pro Jarvis, já com o OK).
    if tipo in ("code", "mudancas"):
        caminho = objeto.get("caminho", "")
        if not isinstance(caminho, str) or len(caminho) > 500 or (tipo == "mudancas" and not caminho):
            raise ErroDeProtocolo(f"'{tipo}' sem um caminho válido")
        return tipo, {"caminho": caminho}
    if tipo == "novo_projeto":
        nome = objeto.get("nome")
        if not isinstance(nome, str) or not nome.strip() or len(nome) > 80:
            raise ErroDeProtocolo("'novo_projeto' sem um nome")
        return tipo, {"nome": nome.strip()}
    if tipo == "git":
        if objeto.get("acao") not in ("commit", "push"):
            raise ErroDeProtocolo("'git' com acao commit ou push")
        return tipo, {"acao": objeto["acao"]}
    # A tela Agendados (etapa 5): apagar um recado pela lixeira, criar escrevendo.
    if tipo == "apagar_recado":
        ident = objeto.get("id")
        if not isinstance(ident, str) or not re.fullmatch(r"[0-9a-f]{10}", ident):
            raise ErroDeProtocolo("'apagar_recado' sem um id válido")
        return tipo, {"id": ident}
    if tipo == "novo_agendado":
        texto = objeto.get("texto")
        if not isinstance(texto, str) or not texto.strip() or len(texto) > 500:
            raise ErroDeProtocolo("'novo_agendado' sem o texto")
        return tipo, {"texto": " ".join(texto.split())}
    # O Modo foco (Ajustes → Tempo e foco, 11/11/2026): minutos; 0 = desliga,
    # -1 = até desligar.
    if tipo == "foco":
        minutos = objeto.get("minutos")
        if minutos not in (0, -1, 30, 60, 120):
            raise ErroDeProtocolo("'foco' com minutos 0, -1, 30, 60 ou 120")
        return tipo, {"minutos": minutos}
    # O Desfazer do modo code (11/11/2026): o cartão de uma resposta ("id"; ""
    # = a última do projeto), um arquivo só ou todos; e o "Desfazer arquivo" do
    # painel Mudanças, contra o último commit ("desfazer_git").
    if tipo == "desfazer":
        ident, arquivo = objeto.get("id", ""), objeto.get("arquivo", "")
        if not isinstance(ident, str) or not re.fullmatch(r"[0-9a-f]{0,32}", ident):
            raise ErroDeProtocolo("'desfazer' com id inválido")
        if not isinstance(arquivo, str) or len(arquivo) > 500:
            raise ErroDeProtocolo("'desfazer' com arquivo inválido")
        return tipo, {"id": ident, "arquivo": arquivo}
    if tipo == "desfazer_git":
        caminho, arquivo = objeto.get("caminho"), objeto.get("arquivo")
        if not isinstance(caminho, str) or not caminho or len(caminho) > 500 \
                or not isinstance(arquivo, str) or not arquivo or len(arquivo) > 500:
            raise ErroDeProtocolo("'desfazer_git' sem caminho e arquivo")
        return tipo, {"caminho": caminho, "arquivo": arquivo}
    # Os botões embaixo da resposta (11/11/2026): "ouvir de novo" e gostei/não gostei.
    if tipo in ("repetir", "avaliar"):
        texto = objeto.get("texto")
        if not isinstance(texto, str) or not texto.strip():
            raise ErroDeProtocolo(f"'{tipo}' sem o texto da resposta")
        if tipo == "repetir":
            return tipo, {"texto": texto.strip()[:MAX_TEXTO]}
        if objeto.get("nota") not in ("boa", "ruim"):
            raise ErroDeProtocolo("'avaliar' com nota boa ou ruim")
        return tipo, {"texto": texto.strip()[:2000], "nota": objeto["nota"]}

    if tipo in ("ler_memoria", "salvar_memoria"):
        ident = objeto.get("id")
        if not isinstance(ident, str) or not re.fullmatch(r"(jarvis|recados|(grupo|pessoa):[\w.-]{1,80})", ident):
            raise ErroDeProtocolo(f"'{tipo}' sem um id de memória válido")
        if tipo == "ler_memoria":
            return tipo, {"id": ident}
        texto, versao = objeto.get("texto"), objeto.get("versao")
        if not isinstance(texto, str) or len(texto) > 200_000:
            raise ErroDeProtocolo("'salvar_memoria' sem texto (ou grande demais)")
        if not isinstance(versao, str) or len(versao) > 64:
            raise ErroDeProtocolo("'salvar_memoria' sem a versão que foi aberta")
        return tipo, {"id": ident, "texto": texto, "versao": versao}

    if tipo in ("abrir", "continuar", "renomear", "apagar", "fixar"):
        sessao = objeto.get("id")
        if not isinstance(sessao, str) or not re.fullmatch(r"[0-9a-fA-F-]{8,64}", sessao):
            raise ErroDeProtocolo(f"'{tipo}' sem um id de conversa válido")
        if tipo == "renomear":
            titulo = objeto.get("titulo")
            if not isinstance(titulo, str) or not titulo.strip() or len(titulo) > 200:
                raise ErroDeProtocolo("'renomear' sem um título válido")
            return tipo, {"id": sessao, "titulo": titulo.strip()}
        if tipo == "fixar":
            return tipo, {"id": sessao, "fixar": objeto.get("fixar") is not False}
        return tipo, {"id": sessao}

    if tipo == "cerebro":
        dados = {}
        for campo in ("modelo", "esforco"):
            valor = objeto.get(campo)
            if valor is not None:
                if not isinstance(valor, str) or len(valor) > 20:
                    raise ErroDeProtocolo(f"'{campo}' inválido")
                dados[campo] = valor
        persona = objeto.get("persona")
        if persona is not None:
            if persona not in ("jarvis", "friday"):
                raise ErroDeProtocolo("'persona' tem que ser jarvis ou friday")
            dados["persona"] = persona
        if not dados:
            raise ErroDeProtocolo("'cerebro' sem modelo, esforço nem persona")
        return tipo, dados

    if tipo == "som":
        # Sem campos: só a lista. Com "saida"/"entrada": a escolha ("" = o
        # padrão do sistema), um nome de aparelho do PipeWire/PulseAudio.
        dados = {}
        for campo in ("saida", "entrada"):
            valor = objeto.get(campo)
            if valor is not None:
                if not isinstance(valor, str) or len(valor) > 300 or \
                        not re.fullmatch(r"[\w.:@+-]*", valor):
                    raise ErroDeProtocolo(f"'{campo}' inválido")
                dados[campo] = valor
        return tipo, dados

    if tipo == "ajustes":
        dados = {}
        volume = objeto.get("volume_voz")
        if volume is not None:
            if not isinstance(volume, int) or isinstance(volume, bool) or not 0 <= volume <= 100:
                raise ErroDeProtocolo("'volume_voz' tem que ser de 0 a 100")
            dados["volume_voz"] = volume
        grupo = objeto.get("grupo_ligado")
        if grupo is not None:
            if not isinstance(grupo, bool):
                raise ErroDeProtocolo("'grupo_ligado' tem que ser true ou false")
            dados["grupo_ligado"] = grupo
        nome = objeto.get("nome")
        if nome is not None:
            if not isinstance(nome, str) or len(nome) > 60:
                raise ErroDeProtocolo("'nome' inválido")
            dados["nome"] = nome
        # O modo code (10/11/2026): quanto ele narra, quanto tempo o microfone
        # fica aberto e quem programa.
        for campo, validos in (("code_narracao", ("pouca", "normal", "muita")),
                               ("code_persona", ("atual", "jarvis", "friday")),
                               ("code_permissao", ("auto", "perguntar", "plano", "olhar")),
                               # Quem atende quando a NOVA liga (Ajustes → Personas, 11/11/2026).
                               ("persona_inicial", ("jarvis", "friday")),
                               ("tema", ("escuro", "claro"))):
            valor = objeto.get(campo)
            if valor is not None:
                if valor not in validos:
                    raise ErroDeProtocolo(f"'{campo}' inválido")
                dados[campo] = valor
        janela = objeto.get("code_janela_s")
        if janela is not None:
            if janela not in (60, 120, 180, 300):
                raise ErroDeProtocolo("'code_janela_s' tem que ser 60, 120, 180 ou 300")
            dados["code_janela_s"] = janela
        return tipo, dados

    if tipo == "conexao":
        # O passo a passo de Ajustes → Conexões (jarvis/conectar.py). A
        # resposta, {"ev": "conexao", ...}, vai só para quem pediu.
        id_, acao, valor = objeto.get("id"), objeto.get("acao", "estado"), objeto.get("valor", "")
        # "vozes": a pasta das vozes dubladas (Ajustes → Voz e som; jarvis/vozes.py).
        if id_ not in ("whatsapp", "grupo", "fora", "celular", "musica", "vozes"):
            raise ErroDeProtocolo("'id' de conexão desconhecido")
        if acao not in ("estado", "conectar", "cancelar", "desconectar", "escolher"):
            raise ErroDeProtocolo("'acao' desconhecida")
        if not isinstance(valor, str) or len(valor) > (1000 if id_ == "vozes" else 200):
            raise ErroDeProtocolo("'valor' inválido")
        return tipo, {"id": id_, "acao": acao, "valor": valor}

    if tipo == "ouvir":
        arquivo = objeto.get("arquivo")
        if not isinstance(arquivo, str) or not arquivo:
            raise ErroDeProtocolo("'ouvir' sem arquivo")
        caminho = Path(arquivo).resolve()
        if caminho.parent != pasta_audio().resolve() or caminho.suffix != ".pcm":
            raise ErroDeProtocolo("'ouvir' só aceita .pcm da pasta de áudio da ponte")
        return tipo, {"arquivo": str(caminho), "anexos": _anexos(objeto), "mudo": _mudo(objeto),
                      "so_dono": objeto.get("so_dono") is True}

    if tipo == "ola":
        quantas = objeto.get("historico", 0)
        if isinstance(quantas, bool) or not isinstance(quantas, int) or quantas < 0:
            raise ErroDeProtocolo("'historico' tem que ser um inteiro não negativo")
        voz = objeto.get("voz", False)
        if not isinstance(voz, bool):
            raise ErroDeProtocolo("'voz' tem que ser true ou false")
        quem = objeto.get("quem", "")
        janela = objeto.get("janela", False)
        if not isinstance(janela, bool):
            raise ErroDeProtocolo("'janela' tem que ser true ou false")
        return tipo, {"historico": min(quantas, MAX_HISTORICO), "voz": voz, "janela": janela,
                      "fluxo": objeto.get("fluxo") is True,
                      "quem": quem if isinstance(quem, str) else ""}
    return tipo, {}


def caminho_socket(configurado: str = "") -> Path:
    """Onde o socket mora. Vazio no config = `$XDG_RUNTIME_DIR/jarvis.sock`.

    O `XDG_RUNTIME_DIR` é `/run/user/1000`: só o próprio usuário entra (0700), é
    apagado no logout, e é o lugar que o sistema reserva para isto.
    """
    if configurado:
        return Path(configurado).expanduser()
    from jarvis import canal
    return canal.pasta() / "jarvis.sock"


def pasta_audio() -> Path:
    """Onde a porta remota deixa as falas gravadas no celular para o "ouvir".
    Dentro do `$XDG_RUNTIME_DIR` (só o usuário entra, some no logout)."""
    from jarvis import canal
    return canal.pasta() / "jarvis-remoto"


def pasta_recebidos() -> Path:
    """Onde ficam as fotos, vídeos e arquivos que o Léo manda do celular.
    Fora do git e fora do $XDG_RUNTIME_DIR: o Claude pode precisar deles
    depois (a porta remota apaga os de mais de 14 dias)."""
    return Path.home() / ".local" / "share" / "jarvis" / "recebidos"


def _mudo(objeto: dict[str, Any]) -> bool:
    mudo = objeto.get("mudo", False)
    if not isinstance(mudo, bool):
        raise ErroDeProtocolo("'mudo' tem que ser true ou false")
    return mudo


def _anexos(objeto: dict[str, Any]) -> list[str]:
    anexos = objeto.get("anexos", [])
    if not isinstance(anexos, list) or len(anexos) > MAX_ANEXOS:
        raise ErroDeProtocolo(f"'anexos' tem que ser uma lista de até {MAX_ANEXOS}")
    pasta = pasta_recebidos().resolve()
    caminhos = []
    for a in anexos:
        if not isinstance(a, str):
            raise ErroDeProtocolo("anexo tem que ser um caminho")
        c = Path(a).resolve()
        if pasta not in c.parents or not c.is_file():
            raise ErroDeProtocolo("anexo fora da pasta de recebidos")
        caminhos.append(str(c))
    return caminhos
