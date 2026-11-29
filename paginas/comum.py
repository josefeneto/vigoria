"""Apoio comum às páginas: estado da sessão, erros junto aos campos e avisos do plano."""

import logging
from collections.abc import Callable
from datetime import UTC, date, datetime
from functools import partial
from typing import Any, Literal, NoReturn
from zoneinfo import ZoneInfo

import streamlit as st
from sqlalchemy.orm import Session, sessionmaker

from paginas import sessao
from paginas import textos as t
from vigoria import config
from vigoria.conteudo.carregar import carregar_avisos
from vigoria.dados import repositorios
from vigoria.dados.gestao import TipoContagem, contar
from vigoria.exportacao import ligacao
from vigoria.exportacao.ligacao import TipoDescarga
from vigoria.exportacao.pdf import plano_pdf
from vigoria.interface.estado import PREFIXO, chave, estado_inicial, para_estado, para_respostas
from vigoria.interface.passos import CAMPOS, respostas_de_questionario
from vigoria.modelos.plano import Plano

ERROS = "erros_passo"  # {campo: mensagem}, preenchido ao carregar em «Seguinte»
PASSO = "passo"
RESULTADO = "resultado"  # PlanoDaConta (dados/repositorios.py) do plano que se está a ver
ERRO_GUARDAR = "erro_guardar"  # o plano gerado não ficou guardado na conta
CONTA_APAGADA = "conta_apagada"  # True/False: a conta de entrada no Auth0 também foi apagada
CARREGADO = "conta_carregada"  # o último plano e as últimas respostas já vieram da conta
TERMINADO_GRAVIDEZ = "terminado_gravidez"

PAGINA_INICIO = "paginas/inicio.py"
PAGINA_QUESTIONARIO = "paginas/questionario.py"
PAGINA_PLANO = "paginas/plano.py"
PAGINA_PROGRESSO = "paginas/progresso.py"
PAGINA_PRIVACIDADE = "paginas/privacidade.py"
PAGINA_CONTA = "paginas/conta.py"
PAGINA_CANCELAR_LEMBRETES = "paginas/cancelar_lembretes.py"
PAGINA_AJUDA = "paginas/ajuda.py"
PAGINA_GESTAO = "paginas/gestao.py"

registo = logging.getLogger(__name__)


def rodape() -> None:
    """Rodapé comum: «Privacidade · Ajuda · contacto», no fim de todas as páginas do menu."""
    # Os «·» entre as ligações são desenhados pelo CSS (estilos.css, .st-key-rodape).
    with st.container(
        horizontal=True,
        horizontal_alignment="center",
        vertical_alignment="center",
        gap=None,
        key="rodape",
    ):
        st.page_link(PAGINA_PRIVACIDADE, label=t.PAGINAS["privacidade"])
        st.page_link(PAGINA_AJUDA, label=t.PAGINAS["ajuda"])
        st.markdown(f"[{t.CONTACTO}](mailto:{t.CONTACTO})", width="content")


def pedir_login() -> None:
    """«Entrar»: o Auth0 trata do registo e da entrada (st.login)."""
    if config.obter_auth0() is None:  # pelo módulo: os testes substituem-na
        st.error(t.LOGIN_POR_CONFIGURAR, icon=":material/key_off:")
    else:
        st.login("auth0")


def pedir_entrada(nome: str) -> None:
    """Sem sessão, num endereço que a exige (a ligação do lembrete abre /progresso, muitas
    vezes no navegador do Gmail, onde a pessoa ainda não entrou): explica e mostra «Entrar».
    """
    pagina = t.PAGINAS[nome]
    st.title(pagina)
    st.info(t.ENTRAR_PRIMEIRO.format(pagina=pagina), icon=":material/lock:")
    if st.button(
        t.ENTRAR, type="primary", icon=":material/login:", width="stretch", key="entrar_primeiro"
    ):
        pedir_login()


def parar() -> NoReturn:
    """Em vez de st.stop() numa página: desenha primeiro o rodapé (app.py já não o desenharia)."""
    rodape()
    st.stop()


def ligacao_ajuda(
    tema: str, rotulo: str = t.COMO_FUNCIONA_LIGACAO, icone: str = ":material/help:"
) -> None:
    """«Como funciona?»: abre a Ajuda com este tema primeiro e aberto."""
    st.page_link(
        PAGINA_AJUDA,
        label=rotulo,
        icon=icone,
        query_params={"tema": tema},
    )


def hoje() -> date:
    """O dia de hoje em Portugal continental."""
    return datetime.now(ZoneInfo("Europe/Lisbon")).date()


def iniciar_estado() -> None:
    """Chaves de todos os widgets do questionário, antes de os desenhar."""
    for k, v in estado_inicial().items():
        st.session_state.setdefault(k, v)
    st.session_state.setdefault(PASSO, "0")


def carregar_da_conta(utilizador_id: int) -> None:
    """No início da sessão: o último plano guardado e as últimas respostas, sem gerar de novo.

    Os consentimentos do passo 0 não vêm preenchidos: voltam a marcar-se em cada plano.
    """
    if st.session_state.get(CARREGADO):
        return
    st.session_state[CARREGADO] = True
    with sessao.fabrica().begin() as s:
        plano = repositorios.ultimo_plano(s, utilizador_id)
        q = repositorios.ultimo_questionario(s, utilizador_id)
    if plano is not None:
        st.session_state[RESULTADO] = plano
    if q is not None:
        consentimentos = {chave(c) for c in CAMPOS["0"]}
        for k, v in para_estado(respostas_de_questionario(q)).items():
            st.session_state[k] = False if k in consentimentos else v


def respostas() -> dict[str, Any]:
    return para_respostas(st.session_state.to_dict())


def apagar_respostas() -> None:
    """Apaga todas as respostas e o plano (gravidez e recomeçar)."""
    for k in list(st.session_state.keys()):
        if isinstance(k, str) and k.startswith(PREFIXO):
            del st.session_state[k]
    for k in (ERROS, RESULTADO):
        st.session_state.pop(k, None)
    st.session_state[PASSO] = "0"


def widget(campo: str, opcao: str | None = None) -> dict[str, Any]:
    """Argumentos comuns: chave e valor guardado na sessão, mesmo noutro passo ou página."""
    return {"key": chave(campo, opcao), "persist_state": "session"}


def erro(campo: str) -> None:
    """Mostra o erro de validação deste campo, se houver."""
    mensagem = st.session_state.get(ERROS, {}).get(campo)
    if mensagem:
        st.error(mensagem, icon=":material/error:")


def avisos(plano: Plano, chave: str) -> None:
    """Avisos de segurança: no fim de cada separador do plano, em caixa bem visível."""
    with st.container(key=f"avisos{chave}"):
        st.warning(
            "\n".join(f"- {a}" for a in plano.avisos),
            title=carregar_avisos().rotulos.plano["avisos"],
            icon=":material/health_and_safety:",
        )


# ---------------------------------------------------------------- Plano em PDF


def _gerar_e_contar(
    gerar: Callable[[], bytes], fabrica: sessionmaker[Session], tipo: TipoContagem
) -> bytes:
    """Gera o ficheiro e soma uma descarga (sem quem). Se a contagem falhar, o ficheiro segue."""
    dados = gerar()
    if dados:
        try:
            with fabrica.begin() as s:
                contar(s, tipo)
        except Exception as e:  # sem o conteúdo: só o tipo do erro
            registo.warning("descarga não contada: %s", type(e).__name__)
    return dados


def contado(gerar: Callable[[], bytes], tipo: TipoContagem) -> Callable[[], bytes]:
    """Para o `data` de st.download_button: corre ao carregar no botão, noutra thread, por
    isso a fábrica da base de dados é lida já aqui."""
    return partial(_gerar_e_contar, gerar, sessao.fabrica(), tipo)


def descarga(
    chave: str,
    tipo: TipoDescarga,
    botao: Callable[[], None],
    rotulo: str,
    icone: str,
    plano_id: int = 0,
    largura: Literal["stretch", "content"] = "stretch",
) -> None:
    """O botão de descarregar e, em produção, a alternativa para a app instalada.

    Na app instalada no ecrã principal, o iPhone abre o ficheiro descarregado por cima
    da app, sem forma de voltar. Aí (CSS, display-mode: standalone) o botão esconde-se e
    aparece uma ligação para /descarregar (web/descarregar.py), uma página com a barra
    «Voltar à Vigoria» e o menu de partilha do telemóvel. Só em produção: em local, o Caddy
    não existe.

    `largura` "content" quando o botão fica numa linha com outros (PDF em «A minha conta» e
    no topo do plano): com "stretch", os dois contentores ocupavam o resto da linha e o
    botão ia para a direita, com o texto partido em duas linhas (29/11/2026, iPhone).
    """
    configuracao = config.obter_configuracao()
    segredo = configuracao.vigoria_segredo_lembretes
    if configuracao.ambiente != "producao" or segredo is None:
        botao()
        return
    with st.container(key=f"descarga_navegador_{chave}", width=largura):
        botao()
    token = ligacao.gerar(
        tipo, sessao.utilizador_id(), sessao.sub(), segredo, datetime.now(UTC), plano_id
    )
    with st.container(key=f"descarga_app_{chave}", width=largura):
        st.link_button(rotulo, ligacao.url(token), icon=icone)


def _pdf_guardado(fabrica: sessionmaker[Session], utilizador_id: int, plano_id: int) -> bytes:
    """Lê o plano da conta e gera o PDF (corre fora do script, ao carregar no botão)."""
    with fabrica.begin() as s:
        guardado = repositorios.obter_plano(s, utilizador_id, plano_id)
    if guardado is None:  # apagado entretanto, ou de outro utilizador
        return b""
    return plano_pdf(guardado.plano, guardado.criado_em, guardado.idade)


def botao_pdf(
    criado_em: datetime,
    *,
    chave: str,
    plano: Plano | None = None,
    idade: int | None = None,
    plano_id: int | None = None,
) -> None:
    """«Descarregar o plano (PDF)». O PDF só se gera quando a pessoa carrega no botão.

    Com `plano` (e a `idade` do questionário), o que está em memória; com `plano_id`,
    lê-o da conta desta sessão. O `plano_id` também serve a ligação da app instalada
    (`descarga`); sem ele (plano por guardar), fica só o botão.
    """
    gerar: Callable[[], bytes]
    if plano is not None:
        gerar = partial(plano_pdf, plano, criado_em, idade)
    else:
        assert plano_id is not None
        # A fábrica e o utilizador lidos aqui: a função corre noutra thread, sem a sessão.
        gerar = partial(_pdf_guardado, sessao.fabrica(), sessao.utilizador_id(), plano_id)
    if criado_em.tzinfo is None:
        criado_em = criado_em.replace(tzinfo=UTC)
    dia = criado_em.astimezone(ZoneInfo("Europe/Lisbon")).date().isoformat()
    dados = contado(gerar, TipoContagem.PDF_DESCARREGADO)

    def botao() -> None:
        st.download_button(
            t.DESCARREGAR_PDF,
            data=dados,
            file_name=t.PDF_FICHEIRO.format(data=dia),
            mime="application/pdf",
            icon=":material/picture_as_pdf:",
            key=chave,
            on_click="ignore",
        )

    if not plano_id:  # plano só em memória (não ficou guardado): só o botão
        botao()
        return
    descarga(
        chave,
        TipoDescarga.PDF,
        botao,
        t.DESCARREGAR_PDF,
        ":material/picture_as_pdf:",
        plano_id,
        largura="content",
    )
