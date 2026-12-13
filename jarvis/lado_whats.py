"""A NOVA completa no WhatsApp dela (12/12/2026, fase 4 do Léo: largar o app e o Tailscale).

Quando quem escreve no privado do número da NOVA é o próprio Léo (conferido pelo NÚMERO, nunca
pelo nome), não é a persona do privado que responde: é uma NOVA igual à da voz do PC, com as
mesmas ferramentas e as mesmas travas. Um terceiro `Agente` (a conversa do WhatsApp, separada
da do PC), sempre no Sonnet ("de jeito nenhum" Opus no WhatsApp, 08/12/2026).

O que ela diz volta como mensagem no privado dele (ou em áudio, se ele mandou áudio); pergunta
dela (AskUserQuestion) vai como mensagem, e a próxima mensagem dele é a resposta.

Liberação (13/12/2026, regra dele): escrito do número dele = faz direto (voz None). Só áudio: a
voz é conferida (jarvis/grupo/audios.py); a dele faz direto, outra pede o sim por escrito
(jarvis/liberacao.py), que também é respondido aqui.
"""
from __future__ import annotations

import queue
import threading
from pathlib import Path
import time

LADO = "whats"
AVISADOS_S = 2 * 3600     # recado/aviso mandado há menos disso entra no contexto da resposta dele


class LadoWhats:
    def __init__(self, agente, grupo, liberacao=None) -> None:
        self.agente = agente
        self.liberacao = liberacao    # o sim por escrito que alguém está esperando
        self.grupo = grupo            # o GrupoFamilia do número dela: manda, grava a voz, baixa
        self.jid = ""                 # o privado dele (onde a resposta vai)
        self.persona = "friday"
        self.em_audio = False         # ele mandou áudio: a resposta vai em áudio
        self._pergunta = None
        self._entrada: queue.Queue = queue.Queue()
        self._avisos: queue.Queue = queue.Queue()
        self._avisados: list[tuple[float, str]] = []   # o que ela mandou pra ele há pouco (recados, avisos)
        threading.Thread(target=self._laco, daemon=True, name="nova-whats").start()
        threading.Thread(target=self._laco_avisos, daemon=True, name="nova-whats-avisos").start()

    # -- o que chega dele ----------------------------------------------------------

    def atender(self, jid: str, persona: str, msgs: list) -> None:
        """As mensagens novas dele no privado da NOVA (já com o áudio em texto)."""
        escritas = " ".join(m.texto for m in msgs if m.midia != "audio" and m.texto)
        if escritas and self.liberacao is not None and self.liberacao.resposta(escritas):
            return      # era o sim/não de uma liberação
        textos, anexos = [], []
        for m in msgs:
            # 13/12/2026: vídeo e documento também (o clipe pro Modo Investigação), não só foto.
            if m.midia in ("image", "video", "document") and m.id:
                caminho = self.grupo.whatsapp.baixar(jid, m.id)
                if caminho:
                    anexos.append(caminho)
            texto = m.texto
            if texto.startswith(("[image", "[video", "[document")):
                texto = texto.split("]", 1)[-1].strip()
            if texto:
                textos.append(texto)
        if not textos and not anexos:
            return
        self.jid, self.persona = jid, persona
        self.em_audio = any(m.midia == "audio" for m in msgs)
        voz = self._voz(msgs)
        contexto = ""
        if anexos:
            contexto = ("[Arquivos que ele mandou, já no PC (foto: abra com o Read; vídeo, áudio ou documento: "
                        "o caminho serve pro que ele pedir, inclusive investigar): " + ", ".join(anexos) + "]")
        recentes = [t for q, t in self._avisados if time.time() - q < AVISADOS_S]
        if recentes:
            # 13/12/2026: "responde pra ela que sim" depois de um recado: ela sabe de qual recado se trata.
            contexto = "\n".join(p for p in (contexto, "[Avisos e recados que você mandou pra ele nesta conversa, "
                                  "há pouco (a resposta dele pode ser sobre eles; responder a quem mandou = "
                                  "whatsapp_mandar pelo número de vocês, ou ligar se ele pedir):\n"
                                  + "\n---\n".join(recentes) + "]") if p)
        texto = "\n".join(textos) or "(mandou só o arquivo)"
        self.grupo.whatsapp.digitando(jid)
        if self._pergunta is not None:
            saida, self._pergunta = self._pergunta, None
            self.agente.responder(saida, texto, voz=voz)
            return
        self.agente.persona = persona
        self.agente.pedir(texto, "whatsapp", contexto, voz=voz)

    def _voz(self, msgs: list):
        """Escreveu (do número dele): None, vale como ele. Só áudio: a voz menos parecida com a
        dele (sem reconhecimento ligado: None, como no PC; sem a nota desse áudio: outra)."""
        if any(m.midia != "audio" and m.texto.strip() for m in msgs):
            return None
        audios = getattr(self.grupo, "_audios", None)
        if audios is None or audios.reconhecer is None:
            return None
        from jarvis.quem_fala import Voz
        vozes = [audios.vozes.get(m.id) or Voz("outra", 0.0, 0.0) for m in msgs if m.midia == "audio"]
        if not vozes:
            return None
        return next((v for v in vozes if v.quem != "leo"), vozes[0])

    def _jid_do_dono(self) -> str:
        dono = getattr(self.grupo.whatsapp, "dono", None)
        try:
            numero = (dono.meu_jid() if dono is not None else "").split("@")[0].split(":")[0]
        except Exception:
            return ""
        return f"{numero}@s.whatsapp.net" if numero else ""

    # -- os avisos que iam pro app (13/12/2026, etapa 4) --------------------------------

    def avisar(self, texto: str) -> None:
        """Um aviso de função pro WhatsApp dele (em segundo plano: quem avisa não espera)."""
        if texto and texto.strip():
            self._avisos.put(texto.strip())

    def _laco_avisos(self) -> None:
        while True:
            texto = self._avisos.get()
            try:
                if self.mandar_liberacao(texto, self.persona):
                    agora = time.time()
                    self._avisados = [(q, t) for q, t in self._avisados if agora - q < AVISADOS_S][-9:] + [(agora, texto)]
            except Exception as e:  # noqa: BLE001 - um aviso que falhou não para os outros
                print(f"  whatsapp (aviso): {e.__class__.__name__}: {e}", flush=True)

    def investigacao_pronta(self, r: dict) -> None:
        """O Modo Investigação terminou (13/12/2026): o relatório e os arquivos no privado dele."""
        def ir():
            jid = self.jid or self._jid_do_dono()
            if not jid:
                return
            persona = r.get("persona") or self.persona
            if r.get("ok"):
                texto = f"*Investigação: {r.get('assunto')}* ({r.get('minutos')} min)\n\n" + (
                    r.get("relatorio_whats") or r.get("resumo") or "")
            else:
                texto = (f"*Investigação: {r.get('assunto')}*\nNão consegui terminar (deu um problema do meu "
                         "lado). O que eu tinha ficou na pasta da investigação no PC.")
            self.mandar_liberacao(texto, persona)
            for arq in r.get("arquivos") or []:
                self.grupo._enviar(jid, persona, Path(arq).stem.replace("-", " ")[:200], arq)
            agora = time.time()
            lembrar = f"{texto[:1500]}\n(pasta da investigação: {r.get('pasta')})"
            self._avisados = [(q, t) for q, t in self._avisados if agora - q < AVISADOS_S][-9:] + [(agora, lembrar)]
        threading.Thread(target=ir, daemon=True, name="nova-whats-investigacao").start()

    def aprovacao(self, a: dict) -> None:
        """Um pedido de alguém (grupo, privado, ligação) que espera o sim dele: vai por mensagem,
        e a resposta escrita dele decide. Respondeu pela voz no PC: a mensagem deixa de valer."""
        def ir():
            from jarvis.nucleo import aprovacoes
            fala = (a.get("fala") or "").strip()
            texto = f"*Pedido de {a.get('quem') or 'alguém'}*\n{a.get('pedido') or ''}"
            if fala:
                texto += f"\n\n{fala}"
            texto += "\n\nLibero? Responde sim ou não."
            vale = lambda: any(p["id"] == a["id"] for p in aprovacoes.pendentes())
            espera = max(0.0, float(a.get("expira_em") or 0) - time.time())
            sim = self.liberacao.perguntar(texto, a.get("persona") or self.persona, espera, vale)
            if sim is not None:
                aprovacoes.responder(a["id"], sim)
        if self.liberacao is not None:
            threading.Thread(target=ir, daemon=True, name="nova-whats-aprovacao").start()

    def mandar_liberacao(self, texto: str, persona: str) -> bool:
        """A pergunta da liberação, escrita, no privado dele (do número da NOVA)."""
        jid = self.jid or self._jid_do_dono()
        if not jid:
            return False
        from jarvis.grupo import quebra
        ok = True
        for parte in quebra.mensagens(texto):
            ok = self.grupo._enviar(jid, persona, self.grupo._com_nome(jid, persona, parte))[0] and ok
        return ok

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
            self.jid = self._jid_do_dono()     # a ligação dele mostrou algo antes de ele escrever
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


class LigacaoDoDono:
    """A ligação do Léo pro número da NOVA (13/12/2026): a NOVA completa, como no PC, sempre no
    Sonnet. Um `Agente` por persona da ligação (só pras ferramentas e travas dele: quem conversa é
    o Cerebro da ligação, que fala frase por frase). O que ela mostrar vai como mensagem pro
    WhatsApp dele (a fila do LadoWhats)."""

    def __init__(self, fabricar, reconhecer=None) -> None:
        self._fabricar = fabricar          # () -> Agente (Sonnet, lado cel, pelo_whats, liberação)
        self._reconhecer = reconhecer      # áudio 16 kHz -> Voz (None: sem reconhecimento, vale como ele)

    def _agente(self, atual: dict, persona: str):
        agentes = atual.setdefault("agentes", {})
        if persona not in agentes:
            ag = self._fabricar()
            ag.persona, ag.na_ligacao = persona, True
            agentes[persona] = ag
        return agentes[persona]

    def opcoes(self, atual: dict, persona: str):
        import dataclasses
        from jarvis.grupo import familia
        ag = self._agente(atual, persona)
        o = ag._opcoes(None)
        nome, dono = familia.NOMES[persona], ag_dono()
        sistema = (o.system_prompt.get("append", "") +
                   f"\n\n## AGORA: ligação de WhatsApp com o {dono}\n"
                   f"Ele ligou pro número da NOVA e chamou você: você é {nome} a ligação inteira, mesmo que ele "
                   f"fale ou chame o outro nome. Você é a NOVA completa, com tudo o que faz no PC.\n"
                   "- A ligação com ele É o Modo Voz (decisão dele, 13/12/2026): o que ele pedir NO PC você faz "
                   "na tela dele com tela_olhar/tela_fazer e o TEU cursor, clicando como uma pessoa, igual no PC; "
                   "nunca por comando pra abrir coisa.\n"
                   "- Tudo o que você escrever é FALADO na hora, frase por frase: no máximo três frases curtas, "
                   "sem lista, link, emoji ou markdown. O que for pra ele LER (lista, link, código, tabela) vai "
                   "pela mostrar, que chega como mensagem no WhatsApp dele. Nada de palco.\n"
                   "- Antes de pesquisar ou de algo que demora, uma frase curtinha dizendo que vai fazer (ela é "
                   "falada enquanto você trabalha, pra linha não ficar muda).\n"
                   "- Fale só da conversa: nunca de transcrição, ferramenta, sistema ou do que veio escrito no "
                   "resultado de uma pesquisa.\n"
                   "- O que ele diz pode chegar com palavra errada. Se não deu pra entender, pergunte de novo, "
                   "curto, como no telefone. Nunca use AskUserQuestion: pergunte falando.\n"
                   "- Cada fala chega marcada com de quem é a voz. Se não for a dele e o pedido precisar de algo "
                   "que só ele pode, diga numa frase que vai pedir pra ele liberar por escrito no WhatsApp.")
        if atual.get("saindo"):
            sistema = sistema.replace(f"Ele ligou pro número da NOVA e chamou você", f"VOCÊ ligou pra ele")
            sistema += (f"\n- Você ligou pra ele por isto (urgente): {atual.get('missao') or ''}. Quando ele atender, "
                        "fale primeiro e conte isso, curto. Ele também recebeu a mensagem.")
        return dataclasses.replace(o, system_prompt={"type": "preset", "preset": "claude_code", "append": sistema},
                                   effort="low", disallowed_tools=["AskUserQuestion"])

    def ouviu(self, atual: dict, persona: str, fala, texto: str) -> None:
        """Cada fala dele: de quem é a voz (as travas olham), e o sim de antes não vale mais."""
        voz = None
        if self._reconhecer is not None and fala is not None:
            try:
                voz = self._reconhecer(fala)
            except Exception:
                from jarvis.quem_fala import Voz
                voz = Voz("outra", 0.0, 0.0)
        atual["voz"] = voz
        ag = self._agente(atual, persona)
        ag.voz, ag._liberado, ag._falas = voz, False, [texto]

    @staticmethod
    def etiqueta(atual: dict) -> str:
        voz = atual.get("voz")
        if voz is None:
            return ""
        from jarvis.agente.agente import etiqueta_da_voz
        return ", " + etiqueta_da_voz(voz)


def ag_dono() -> str:
    from jarvis.agente.agente import _dono
    return _dono()
