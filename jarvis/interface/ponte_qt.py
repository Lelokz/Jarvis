"""A ponte vista pelo Qt: evento do socket vira sinal.

Uma thread só conversa com o socket; ela emite os sinais, e o Qt entrega na
thread da interface (conexão automática = enfileirada quando as threads são
diferentes). O QML só enxerga sinais e um método para mandar texto.

A reconexão mora aqui, e não na janela: o Léo testou abrir a interface ANTES
do assistente existir, e é assim que ele vai usar — abrir a janela sem se
importar se o Jarvis já está rodando.
"""

from __future__ import annotations

import threading
import time
from pathlib import Path

from PySide6.QtCore import QObject, QUrl, Signal, Slot
from PySide6.QtGui import QGuiApplication

from jarvis.ponte import recebidos
from jarvis.ponte.cliente import Cliente

ESPERA_ENTRE_TENTATIVAS_S = 1.0
# Onde vão as imagens coladas com Ctrl+V antes de virarem anexo (o envio as
# copia para a pasta de recebidos). Limpa as de mais de um dia.
COLADOS = Path.home() / ".cache" / "jarvis" / "colados"
# Quantas falas anteriores a janela pede ao conectar. O assistente guarda até
# 200 e devolve o que tiver — este número é o que a conversa mostra ao abrir,
# inclusive quando a janela foi fechada e reaberta no meio do dia.
PEDIR_HISTORICO = 80


class PonteQt(QObject):
    estadoMudou = Signal(str)
    nivelMudou = Signal(float)
    falaTrecho = Signal(str, float)        # uma frase dela começando a tocar, e a duração (Modo Ajudante)
    falaNivel = Signal(float)              # o volume da voz dela tocando (a cada 0,1 s)
    ajudanteMudou = Signal(bool)           # o Modo Ajudante ligou/desligou
    pausaMudou = Signal(bool)              # a pausa do Modo Ajudante
    capriLugar = Signal(str, str, str)     # 16/12: ele mandou ela pra um lugar (onde, janela, modo)
    capriMira = Signal(int, int, str)      # a Capri vai clicar/apontar ali (x, y da tela, ação): o corpo vai junto
    palcoPedido = Signal("QVariant")       # o palco do Ajudante: {acao, id, onde, qml, chave}
    voceDisse = Signal(str, str)           # texto, origem
    jarvisDisse = Signal(str, str, bool, list)   # texto, ação, perguntando, opções
    conexaoMudou = Signal(bool)
    sessaoRecebida = Signal(str, str)      # nome do Jarvis, caminho do log
    historicoRecebido = Signal(list)       # a conversa que já existia
    memoriaRecebida = Signal(list, list)   # fatos, conversas (mais nova primeiro)
    avisoMudou = Signal(str, float)        # "ok"|"limite"|"offline", volta_em (época, 0 = não sei)
    mostrar = Signal(str, str)             # título, texto em markdown (vai para a janela)
    atividade = Signal(str)                # o que o Claude está fazendo agora
    anexoFalhou = Signal(str)              # não deu para copiar/mandar o anexo
    memoriaTexto = Signal(str)             # o CLAUDE.md inteiro, em markdown
    # A aba Memórias (25/10/2026): a lista, uma aberta e o resultado do salvar.
    memoriasLista = Signal("QVariant")     # [{id, titulo, tipo, atualizado}]
    memoriaAberta = Signal(str, str, str, str)          # id, título, texto, versão
    memoriaSalva = Signal(str, bool, bool, str, str)    # id, ok, conflito, texto, versão
    # A janela grande (protocolo v3).
    cerebroMudou = Signal(str, str, str, str)   # modelo, esforço, persona, cor da persona ("" = a dos Ajustes)
    localMudou = Signal(bool, str)               # o modo Local está disponível, e o nome do modelo
    jogoMudou = Signal(str)                      # o modo jogo: o nome do jogo aberto ("" = não está jogando)
    gravandoMudou = Signal(bool)                 # o modo gravação: o OBS está gravando (o Jarvis fica quieto)
    conversaAtual = Signal(str, list, bool)  # id, falas, veio com as falas (troca)
    conversasRecebidas = Signal(list)      # a barra lateral
    conversaRecebida = Signal(str, list)   # uma conversa aberta só para ler
    erroRecebido = Signal(str)             # "espera ele terminar", pedido inválido
    usoMudou = Signal(float, float, float, float)  # 5 h (uso, volta_em), semana (uso, volta_em)
    escrevendo = Signal(int, str, bool, bool)      # bloco, pedaço, fim, descartar
    conexaoMudou = Signal("QVariant")      # o passo a passo de uma conexão (Ajustes → Conexões)
    somMudou = Signal("QVariant")          # aparelhos de som: o evento "som" inteiro (Ajustes)
    ajustesMudou = Signal("QVariant")      # volume da voz, nome, grupo e conexões (Ajustes)
    # O modo code (beta 0.18.0, 10/11/2026).
    codeMudou = Signal(str, str)           # nome do projeto, caminho ("" = fora do modo code)
    projetosRecebidos = Signal("QVariant") # [{nome, caminho}]
    mudancasRecebidas = Signal("QVariant") # {caminho, git, arquivos, diff, ramo, a_frente, remoto}
    # O modo code refeito (etapa 3 do tchan, 11/11/2026).
    alteracoesRecebidas = Signal("QVariant")  # o cartão "Alterou N arquivos" {id, arquivos, mais, menos...}
    desfeitoRecebido = Signal("QVariant")     # {id, caminho, desfeito, voltaram}
    terminalRecebido = Signal("QVariant")     # {id, cmd} ou {id, saida, erro} ou {limpar}
    planoRecebido = Signal("QVariant")        # [{texto, estado}]
    contextoRecebido = Signal("QVariant")     # {pct, usados, max}
    agendadosRecebidos = Signal("QVariant")   # a tela Agendados {recados, rotinas} (etapa 5)
    feitosRecebidos = Signal("QVariant")      # a galeria Feitos [{id, caminho, nome, tipo...}] (etapa 5)
    estatisticasRecebidas = Signal("QVariant")  # Ajustes → Uso e Tempo e foco {uso, conversa, pedidos}
    programandoRecebido = Signal("QVariant")  # a seção "Programando" da lateral [{nome, caminho, quando, pendentes}]

    def __init__(self, caminho: Path, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._caminho = Path(caminho)
        self._cliente: Cliente | None = None
        self._parar = threading.Event()
        self._thread = threading.Thread(target=self._laco, name="ponte", daemon=True)

    def iniciar(self) -> None:
        self._thread.start()

    def encerrar(self) -> None:
        self._parar.set()
        cliente = self._cliente
        if cliente is not None:
            cliente.fechar()

    @Slot(str, result=bool)
    def enviarTexto(self, texto: str) -> bool:
        """Chamado pelo QML. Devolve False quando não há ninguém do outro lado."""
        cliente = self._cliente
        if cliente is None or not texto.strip():
            return False
        try:
            cliente.enviar_texto(texto)
        except OSError:
            return False
        return True

    @Slot(str, list, result=bool)
    def enviarComAnexos(self, texto: str, arquivos: list) -> bool:
        """O texto com os anexos do clipe (ou arrastados para a janela). Os
        arquivos são copiados para a pasta de recebidos (a única de onde a ponte
        aceita anexo) numa thread, para um vídeo grande não travar a janela."""
        cliente = self._cliente
        if cliente is None:
            return False
        caminhos = [Path(QUrl(str(a)).toLocalFile() or str(a)) for a in arquivos]

        def copiar_e_mandar() -> None:
            try:
                copiados = [str(recebidos.copiar(c)) for c in caminhos if c.is_file()]
                cliente.enviar_texto(texto.strip() or "Olha isso.", copiados)
            except OSError as e:
                self.anexoFalhou.emit(f"não consegui mandar o anexo ({e.strerror or e})")

        threading.Thread(target=copiar_e_mandar, name="anexos", daemon=True).start()
        return True

    @Slot(result=bool)
    def pedirMemoria(self) -> bool:
        cliente = self._cliente
        if cliente is None:
            return False
        try:
            cliente.pedir_memoria()
        except OSError:
            return False
        return True

    def _pedir(self, objeto: dict) -> bool:
        cliente = self._cliente
        if cliente is None:
            return False
        try:
            cliente.enviar(objeto)
        except OSError:
            return False
        return True

    @Slot(result=bool)
    def pedirMemorias(self) -> bool:
        return self._pedir({"pedir": "memorias"})

    @Slot(str, result=bool)
    def lerMemoria(self, ident: str) -> bool:
        return self._pedir({"pedir": "ler_memoria", "id": ident})

    @Slot(str, str, str, result=bool)
    def salvarMemoria(self, ident: str, texto: str, versao: str) -> bool:
        return self._pedir({"pedir": "salvar_memoria", "id": ident, "texto": texto, "versao": versao})

    @Slot(result=bool)
    def pedirConversas(self) -> bool:
        return self._pedir({"pedir": "conversas"})

    @Slot(str, result=bool)
    def abrirConversa(self, sessao: str) -> bool:
        return self._pedir({"pedir": "abrir", "id": sessao})

    @Slot(result=bool)
    def novaConversa(self) -> bool:
        return self._pedir({"pedir": "nova"})

    @Slot(str, result=bool)
    def continuarConversa(self, sessao: str) -> bool:
        return self._pedir({"pedir": "continuar", "id": sessao})

    @Slot(result=bool)
    def pedirSom(self) -> bool:
        return self._pedir({"pedir": "som"})

    @Slot(str, str, str, result=bool)
    def conexao(self, id_: str, acao: str, valor: str) -> bool:
        return self._pedir({"pedir": "conexao", "id": id_, "acao": acao, "valor": valor})

    @Slot(result=bool)
    def pedirAjustes(self) -> bool:
        """Os ajustes de novo (com o estado das conexões de agora)."""
        return self._pedir({"pedir": "ajustes"})

    @Slot(int, result=bool)
    def mudarVolumeVoz(self, volume: int) -> bool:
        return self._pedir({"pedir": "ajustes", "volume_voz": max(0, min(100, int(volume)))})

    @Slot(bool, result=bool)
    def mudarGrupo(self, ligado: bool) -> bool:
        return self._pedir({"pedir": "ajustes", "grupo_ligado": bool(ligado)})

    @Slot(str, result=bool)
    def mudarNome(self, nome: str) -> bool:
        return self._pedir({"pedir": "ajustes", "nome": nome.strip()[:60]})

    # -- o modo code (beta 0.18.0) -------------------------------------------

    @Slot(result=bool)
    def pedirProjetos(self) -> bool:
        return self._pedir({"pedir": "projetos"})

    @Slot(str, result=bool)
    def entrarCode(self, caminho: str) -> bool:
        """"" = sair do modo code."""
        return self._pedir({"pedir": "code", "caminho": caminho})

    @Slot(str, result=bool)
    def pedirMudancas(self, caminho: str) -> bool:
        return self._pedir({"pedir": "mudancas", "caminho": caminho})

    @Slot(str, result=bool)
    def novoProjeto(self, nome: str) -> bool:
        return self._pedir({"pedir": "novo_projeto", "nome": nome.strip()[:80]})

    @Slot(str, result=bool)
    def git(self, acao: str) -> bool:
        return self._pedir({"pedir": "git", "acao": acao})

    @Slot(str, "QVariant", result=bool)
    def mudarAjusteCode(self, chave: str, valor) -> bool:
        if chave not in ("code_narracao", "code_janela_s", "code_persona", "code_permissao", "persona_inicial", "tema"):
            return False
        return self._pedir({"pedir": "ajustes", chave: int(valor) if chave == "code_janela_s" else str(valor)})

    # A lateral nova (etapa 5 do tchan): Agendados e Feitos.
    @Slot(result=bool)
    def pedirAgendados(self) -> bool:
        return self._pedir({"pedir": "agendados"})

    @Slot(str, result=bool)
    def apagarRecado(self, ident: str) -> bool:
        return self._pedir({"pedir": "apagar_recado", "id": ident})

    @Slot(str, result=bool)
    def novoAgendado(self, texto: str) -> bool:
        return bool(texto.strip()) and self._pedir({"pedir": "novo_agendado", "texto": texto.strip()[:500]})

    @Slot(result=bool)
    def pedirFeitos(self) -> bool:
        return self._pedir({"pedir": "feitos"})

    # Ajustes → Uso e Tempo e foco (etapa 4 do tchan).
    @Slot(result=bool)
    def pedirEstatisticas(self) -> bool:
        return self._pedir({"pedir": "estatisticas"})

    @Slot(int, result=bool)
    def mudarFoco(self, minutos: int) -> bool:
        """0 = desliga, -1 = até desligar."""
        return minutos in (0, -1, 30, 60, 120) and self._pedir({"pedir": "foco", "minutos": minutos})

    @Slot(str, str, result=bool)
    def desfazer(self, ident: str, arquivo: str) -> bool:
        """O Desfazer do cartão (arquivo "" = todos os da resposta)."""
        return self._pedir({"pedir": "desfazer", "id": ident, "arquivo": arquivo})

    @Slot(str, str, result=bool)
    def desfazerGit(self, caminho: str, arquivo: str) -> bool:
        """O "Desfazer arquivo" do painel Mudanças (volta ao último commit)."""
        return self._pedir({"pedir": "desfazer_git", "caminho": caminho, "arquivo": arquivo})

    # Os botões embaixo da resposta (beta 0.18.5).
    @Slot(str, result=bool)
    def repetir(self, texto: str) -> bool:
        return bool(texto.strip()) and self._pedir({"pedir": "repetir", "texto": texto[:8000]})

    @Slot(str, str, result=bool)
    def avaliar(self, texto: str, nota: str) -> bool:
        return bool(texto.strip()) and nota in ("boa", "ruim") and \
            self._pedir({"pedir": "avaliar", "texto": texto[:2000], "nota": nota})

    @Slot(str, str, result=bool)
    def escolherSom(self, tipo: str, aparelho: str) -> bool:
        """tipo = "saida" ou "entrada"; aparelho "" = o padrão do sistema."""
        return self._pedir({"pedir": "som", tipo: aparelho})

    @Slot(str, str, result=bool)
    def definirCerebro(self, modelo: str, esforco: str) -> bool:
        pedido = {"pedir": "cerebro"}
        if modelo:
            pedido["modelo"] = modelo
        if esforco:
            pedido["esforco"] = esforco
        return self._pedir(pedido)

    @Slot(str, result=bool)
    def definirPersona(self, persona: str) -> bool:
        """Quem responde: "jarvis" ou "friday" (o seletor da barra de escrever)."""
        return self._pedir({"pedir": "cerebro", "persona": persona})

    @Slot(str, str, result=bool)
    def renomearConversa(self, sessao: str, titulo: str) -> bool:
        return self._pedir({"pedir": "renomear", "id": sessao, "titulo": titulo})

    @Slot(str, result=bool)
    def apagarConversa(self, sessao: str) -> bool:
        return self._pedir({"pedir": "apagar", "id": sessao})

    @Slot(str, bool, result=bool)
    def fixarConversa(self, sessao: str, fixar: bool) -> bool:
        return self._pedir({"pedir": "fixar", "id": sessao, "fixar": fixar})

    @Slot(result=bool)
    def parar(self) -> bool:
        return self._pedir({"pedir": "parar"})

    @Slot(result=bool)
    def pausar(self) -> bool:
        """O ❚❚ da barra do Modo Ajudante: pausa ou continua, sem cancelar."""
        return self._pedir({"pedir": "pausar"})

    @Slot(str, str, result=bool)
    def palcoResultado(self, chave: str, erro: str) -> bool:
        """O palco desenhou (erro "") ou não: a ferramenta dela está esperando."""
        return self._pedir({"pedir": "palco_resultado", "chave": chave, "erro": erro})

    @Slot(str, str, result=bool)
    def whatsEscrever(self, chat: str, texto: str) -> bool:
        """O Léo escreveu na caixinha do pop-up do WhatsApp: a NOVA manda."""
        return self._pedir({"pedir": "whats_escrever", "chat": chat, "texto": texto})

    @Slot(result=bool)
    def entrarAjudante(self) -> bool:
        """A janela sumiu (minimizou, foi pra bandeja): o Modo NOVA liga."""
        return self._pedir({"pedir": "entrar_ajudante"})

    @Slot(result=bool)
    def capriApareceu(self) -> bool:
        """A Capri grandona já está na tela acenando (16/12): agora ela pode dar oi."""
        return self._pedir({"pedir": "capri_apareceu"})

    @Slot(result=bool)
    def fecharBarra(self) -> bool:
        """O ✕ da barra do Modo Voz (14/11): para tudo e ela dorme."""
        return self._pedir({"pedir": "fechar_barra"})

    @Slot(result=bool)
    def sairAjudante(self) -> bool:
        """O ✕ da barra do Modo Ajudante: avisa o cérebro (volta o esforço dele)."""
        return self._pedir({"pedir": "sair_ajudante"})

    @Slot(result=list)
    def colar(self) -> list:
        """O Ctrl+V da barra de escrever. Imagem na área de transferência (um
        print) vira arquivo; arquivos copiados no gerenciador vêm como estão.
        Devolve as URLs para anexar, ou [] quando é só texto (cola normal)."""
        dados = QGuiApplication.clipboard().mimeData()
        if dados is None:
            return []
        if dados.hasUrls():
            arquivos = [u.toString() for u in dados.urls() if u.isLocalFile() and Path(u.toLocalFile()).is_file()]
            if arquivos:
                return arquivos
        if dados.hasImage():
            imagem = QGuiApplication.clipboard().image()
            if imagem.isNull():
                return []
            COLADOS.mkdir(parents=True, exist_ok=True)
            agora = time.time()
            for velho in COLADOS.glob("*.png"):
                if agora - velho.stat().st_mtime > 86400:
                    velho.unlink(missing_ok=True)
            destino = COLADOS / time.strftime("colado-%Y%m%d-%H%M%S.png")
            if imagem.save(str(destino), "PNG"):
                return [QUrl.fromLocalFile(str(destino)).toString()]
        return []

    @Slot(str)
    def copiar(self, texto: str) -> None:
        QGuiApplication.clipboard().setText(texto)

    # ----------------------------------------------------------------------

    def _laco(self) -> None:
        while not self._parar.is_set():
            cliente = Cliente(self._caminho, quem="interface")
            try:
                cliente.conectar(historico=PEDIR_HISTORICO)
            except OSError:
                time.sleep(ESPERA_ENTRE_TENTATIVAS_S)
                continue
            self._cliente = cliente
            self.conexaoMudou.emit(True)
            try:
                for evento in cliente.eventos():
                    self._tratar(evento)
                    if self._parar.is_set():
                        break
            except (OSError, ValueError):
                pass
            self._cliente = None
            self.conexaoMudou.emit(False)
            cliente.fechar()

    def _tratar(self, ev: dict) -> None:
        tipo = ev.get("ev")
        if tipo == "estado":
            self.estadoMudou.emit(str(ev.get("estado", "")))
        elif tipo == "nivel":
            self.nivelMudou.emit(float(ev.get("v", 0.0)))
        elif tipo == "fala_trecho":
            self.falaTrecho.emit(str(ev.get("texto", "")), float(ev.get("dur", 0.0)))
        elif tipo == "fala_nivel":
            self.falaNivel.emit(float(ev.get("v", 0.0)))
        elif tipo == "ajudante":
            self.ajudanteMudou.emit(bool(ev.get("ligado")))
        elif tipo == "ajudante_pausa":
            self.pausaMudou.emit(bool(ev.get("pausado")))
        elif tipo == "capri_lugar":
            self.capriLugar.emit(str(ev.get("onde") or ""), str(ev.get("janela") or ""), str(ev.get("modo") or ""))
        elif tipo == "capri_mira":
            self.capriMira.emit(int(ev.get("x") or 0), int(ev.get("y") or 0), str(ev.get("acao") or ""))
        elif tipo == "palco":
            self.palcoPedido.emit({k: str(ev.get(k, "")) for k in ("acao", "id", "onde", "qml", "chave", "chat")})
        elif tipo == "voce_disse":
            self.voceDisse.emit(str(ev.get("texto", "")), str(ev.get("origem", "")))
        elif tipo == "jarvis_disse":
            self.jarvisDisse.emit(str(ev.get("texto", "")), str(ev.get("acao") or ""),
                                  bool(ev.get("perguntando")), list(ev.get("opcoes") or []))
        elif tipo == "memoria":
            self.memoriaRecebida.emit(list(ev.get("fatos") or []),
                                      list(ev.get("conversas") or []))
            self.memoriaTexto.emit(str(ev.get("texto") or ""))
        elif tipo == "memorias":
            self.memoriasLista.emit(list(ev.get("lista") or []))
        elif tipo == "memoria_aberta":
            self.memoriaAberta.emit(str(ev.get("id") or ""), str(ev.get("titulo") or ""),
                                    str(ev.get("texto") or ""), str(ev.get("versao") or ""))
        elif tipo == "memoria_salva":
            self.memoriaSalva.emit(str(ev.get("id") or ""), bool(ev.get("ok")), bool(ev.get("conflito")),
                                   str(ev.get("texto") or ""), str(ev.get("versao") or ""))
        elif tipo == "cerebro":
            self.cerebroMudou.emit(str(ev.get("modelo") or ""), str(ev.get("esforco") or ""),
                                   str(ev.get("persona") or "jarvis"), str(ev.get("cor_persona") or ""))
            self.localMudou.emit(bool(ev.get("local")), str(ev.get("local_nome") or ""))
            self.jogoMudou.emit(str(ev.get("jogo") or ""))
            self.gravandoMudou.emit(bool(ev.get("gravando")))
            self.codeMudou.emit(str(ev.get("code") or ""), str(ev.get("code_caminho") or ""))
        elif tipo == "conversa_atual":
            self.conversaAtual.emit(str(ev.get("id") or ""), list(ev.get("falas") or []),
                                    "falas" in ev)
        elif tipo == "conversas":
            self.conversasRecebidas.emit(list(ev.get("lista") or []))
        elif tipo == "conexao":
            self.conexaoMudou.emit({k: v for k, v in ev.items() if k != "ev"})
        elif tipo == "som":
            self.somMudou.emit({k: v for k, v in ev.items() if k != "ev"})
        elif tipo == "ajustes":
            self.ajustesMudou.emit({k: v for k, v in ev.items() if k != "ev"})
        elif tipo == "projetos":
            self.projetosRecebidos.emit(list(ev.get("lista") or []))
            self.programandoRecebido.emit(list(ev.get("programando") or []))
        elif tipo == "mudancas":
            self.mudancasRecebidas.emit({k: v for k, v in ev.items() if k != "ev"})
        elif tipo == "agendados":
            self.agendadosRecebidos.emit({k: v for k, v in ev.items() if k != "ev"})
        elif tipo == "feitos":
            self.feitosRecebidos.emit(list(ev.get("lista") or []))
        elif tipo == "estatisticas":
            self.estatisticasRecebidas.emit({k: v for k, v in ev.items() if k != "ev"})
        elif tipo == "alteracoes":
            self.alteracoesRecebidas.emit({k: v for k, v in ev.items() if k != "ev"})
        elif tipo == "desfeito":
            self.desfeitoRecebido.emit({k: v for k, v in ev.items() if k != "ev"})
        elif tipo == "terminal":
            self.terminalRecebido.emit({k: v for k, v in ev.items() if k != "ev"})
        elif tipo == "plano":
            self.planoRecebido.emit(list(ev.get("itens") or []))
        elif tipo == "contexto":
            self.contextoRecebido.emit({k: v for k, v in ev.items() if k != "ev"})
        elif tipo == "conversa":
            self.conversaRecebida.emit(str(ev.get("id") or ""), list(ev.get("falas") or []))
        elif tipo == "erro":
            self.erroRecebido.emit(str(ev.get("motivo") or ""))
        elif tipo == "escrevendo":
            self.escrevendo.emit(int(ev.get("bloco") or 0), str(ev.get("delta") or ""),
                                 bool(ev.get("fim")), bool(ev.get("descartar")))
        elif tipo == "uso":
            c, s = ev.get("cinco_horas") or {}, ev.get("semana") or {}
            self.usoMudou.emit(float(c.get("uso") or -1), float(c.get("volta_em") or 0),
                               float(s.get("uso") or -1), float(s.get("volta_em") or 0))
        elif tipo == "aviso":
            self.avisoMudou.emit(str(ev.get("situacao") or "ok"), float(ev.get("volta_em") or 0))
        elif tipo == "mostrar":
            self.mostrar.emit(str(ev.get("titulo") or ""), str(ev.get("texto") or ""))
        elif tipo == "atividade":
            self.atividade.emit(str(ev.get("texto") or ""))
        elif tipo == "historico":
            self.historicoRecebido.emit(list(ev.get("falas") or []))
        elif tipo == "sessao":
            self.sessaoRecebida.emit(str(ev.get("nome", "")), str(ev.get("log", "")))
