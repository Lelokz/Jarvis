"""A NOVA completa no WhatsApp dela (12/12/2026, fase 4 do Léo: largar o app e o Tailscale).

Quando quem escreve no privado do número da NOVA é o próprio Léo (conferido pelo NÚMERO, nunca
pelo nome), não é a persona do privado que responde: é uma NOVA igual à da voz do PC, com as
mesmas ferramentas e as mesmas travas. Um terceiro `Agente` (a conversa do WhatsApp, separada
da do PC), sempre no Sonnet ("de jeito nenhum" Opus no WhatsApp, 08/12/2026).

O que ela diz volta como mensagem no privado dele (ou em áudio, se ele mandou áudio); pergunta
dela (AskUserQuestion) vai como mensagem, e a próxima mensagem dele é a resposta.
"""
from __future__ import annotations

import queue
import threading

LADO = "whats"


class LadoWhats:
    def __init__(self, agente, grupo) -> None:
        self.agente = agente
        self.grupo = grupo            # o GrupoFamilia do número dela: manda, grava a voz, baixa
        self.jid = ""                 # o privado dele (onde a resposta vai)
        self.persona = "friday"
        self.em_audio = False         # ele mandou áudio: a resposta vai em áudio
        self._pergunta = None
        self._entrada: queue.Queue = queue.Queue()
        threading.Thread(target=self._laco, daemon=True, name="nova-whats").start()

    # -- o que chega dele ----------------------------------------------------------

    def atender(self, jid: str, persona: str, msgs: list) -> None:
        """As mensagens novas dele no privado da NOVA (já com o áudio em texto)."""
        textos, anexos = [], []
        for m in msgs:
            if m.midia == "image" and m.id:
                caminho = self.grupo.whatsapp.baixar(jid, m.id)
                if caminho:
                    anexos.append(caminho)
            texto = m.texto
            if texto.startswith("[image"):
                texto = texto.split("]", 1)[-1].strip()
            if texto:
                textos.append(texto)
        if not textos and not anexos:
            return
        self.jid, self.persona = jid, persona
        self.em_audio = any(m.midia == "audio" for m in msgs)
        contexto = ""
        if anexos:
            contexto = ("[Fotos que ele mandou, já no PC (abra com o Read): " + ", ".join(anexos) + "]")
        texto = "\n".join(textos) or "(mandou só a foto)"
        self.grupo.whatsapp.digitando(jid)
        if self._pergunta is not None:
            saida, self._pergunta = self._pergunta, None
            self.agente.responder(saida, texto)
            return
        self.agente.persona = persona
        self.agente.pedir(texto, "whatsapp", contexto)

    # -- o que sai dela --------------------------------------------------------------

    def _laco(self) -> None:
        while True:
            try:
                s = self.agente.saidas.get(timeout=1)
            except queue.Empty:
                continue
            try:
                self._saida(s)
            except Exception as e:  # noqa: BLE001 - uma resposta com problema não para o lado
                print(f"  whatsapp (dono): a resposta falhou ({e.__class__.__name__}: {e})", flush=True)

    def _saida(self, s) -> None:
        if not self.jid:
            return
        if s.tipo == "atividade":
            self.grupo.whatsapp.digitando(self.jid)
        elif s.tipo == "mostrar":
            self._mandar("\n".join(p for p in (f"*{s.titulo}*" if s.titulo else "", s.texto) if p), escrito=True)
        elif s.tipo == "perguntar":
            self._pergunta = s
            opcoes = "\n".join(f"• {o}" for o in (s.opcoes or []))
            self._mandar("\n".join(p for p in (s.texto, opcoes) if p), escrito=bool(opcoes))
        elif s.tipo == "fim":
            texto = "" if s.interrompido else (s.texto or "").strip()
            if s.janela and not s.interrompido:
                self._mandar(s.janela, escrito=True)
            if texto and not texto.endswith("[calado]"):
                self._mandar(texto)
        elif s.tipo == "erro":
            self._mandar("Acabou o meu limite por agora." if s.texto == "limite"
                         else "Deu um problema aqui do meu lado. Tenta de novo?", escrito=True)

    def _mandar(self, texto: str, escrito: bool = False) -> None:
        texto = texto.strip()
        if not texto:
            return
        if self.em_audio and not escrito and self.grupo._falar is not None:
            if self.grupo._mandar_audio(self.jid, self.persona, texto):
                return
        from jarvis.grupo import quebra
        for parte in quebra.mensagens(texto):
            self.grupo._enviar(self.jid, self.persona, self.grupo._com_nome(self.jid, self.persona, parte))
