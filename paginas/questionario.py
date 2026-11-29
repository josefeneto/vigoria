"""Questionário em passos (docs/dominio/QUESTIONARIO.md): um passo por ecrã.

As respostas ficam nas chaves «q.*» de st.session_state (paginas/comum.py); a validação,
as decisões e a geração vêm de vigoria.interface e vigoria.motor.
"""

import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import streamlit as st

from paginas import componentes, comum, sessao
from paginas import textos as t
from paginas.estilos import ICONES_PASSOS
from paginas.textos_privacidade import privacidade
from vigoria.config import obter_configuracao
from vigoria.conteudo.carregar import carregar_avisos
from vigoria.dados import repositorios
from vigoria.interface.decisoes import avisos_passo_objetivo, decisoes_estrategia, imc_com_classe
from vigoria.interface.erros import classificar_erro
from vigoria.interface.estado import (
    FORCA_TONUS,
    OBJETIVO_KG,
    OBJETIVO_TIPO,
    chave,
    para_estado,
)
from vigoria.interface.passos import (
    CAMPOS,
    PASSOS,
    REFEICOES,
    controladas_aplicaveis,
    escolha_sem_conflito,
    limitacoes_com_gravidade,
    montar_questionario,
    respostas_de_questionario,
    tem_gravidez,
    validar_passo,
)
from vigoria.llm.base import aviso_de_espera
from vigoria.llm.escolha import criar_provedor
from vigoria.modelos.questionario import Questionario
from vigoria.motor.estrategia import gerar_estrategia
from vigoria.motor.fila import vez_na_fila
from vigoria.motor.limite_diario import inicio_do_dia, inicio_do_mes, pode_gerar
from vigoria.motor.pipeline import ResultadoPipeline, gerar_plano_verificado
from vigoria.regras import textos as avisos_motor
from vigoria.regras.textos import numero

registo = logging.getLogger(__name__)
PERSONA_TESTE = Path(__file__).resolve().parents[1] / "exemplos" / "persona_teste.json"
A_GERAR = "a_gerar"
ERRO_GERACAO = "erro_geracao"
# A pessoa já abriu a política nesta sessão, ou já a aceitou nesta versão (sem «q.»: não
# é uma resposta e não se apaga ao recomeçar).
POLITICA_VISTA = "politica_vista"
ABRIR_POLITICA = "abrir_politica"  # chave do botão
W = comum.widget
ESPIRITUOSAS_DL = [x / 2 for x in range(11)]  # 0 a 5 dl, de 0,5 em 0,5

comum.iniciar_estado()


# ---------------------------------------------------------------- Navegação (callbacks)


def _ir_para(passo: str) -> None:
    st.session_state[comum.PASSO] = passo
    st.session_state.pop(comum.ERROS, None)


def _seguinte() -> None:
    passo = st.session_state[comum.PASSO]
    r = comum.respostas()
    erros = validar_passo(passo, r)
    if erros:
        st.session_state[comum.ERROS] = {e.campo: t.mensagem_erro(e) for e in erros}
        return
    if passo == "2a" and tem_gravidez(r):
        comum.apagar_respostas()
        st.session_state[comum.TERMINADO_GRAVIDEZ] = True
        return
    _ir_para(PASSOS[PASSOS.index(passo) + 1])


def _anterior() -> None:
    passo = st.session_state[comum.PASSO]
    _ir_para(PASSOS[PASSOS.index(passo) - 1])


def _recomecar() -> None:
    comum.apagar_respostas()
    st.session_state.pop(comum.TERMINADO_GRAVIDEZ, None)


def _preencher_persona() -> None:
    if obter_configuracao().ambiente != "local":
        return
    q = Questionario.model_validate_json(PERSONA_TESTE.read_text("utf-8"))
    for k, v in para_estado(respostas_de_questionario(q)).items():
        st.session_state[k] = v
    _ir_para("7")


def _pedir_geracao() -> None:
    st.session_state[A_GERAR] = True
    st.session_state.pop(ERRO_GERACAO, None)


# ---------------------------------------------------------------- Widgets


def _pills(campo: str, opcoes: dict[str, str]) -> None:
    """Escolha múltipla; nas que têm «Nenhum(a)», essa opção desmarca as outras e vice-versa."""
    k = chave(campo)
    antes = f"_antes.{campo}"  # sem o prefixo «q.»: não é uma resposta

    def _sem_conflito() -> None:
        st.session_state[k] = escolha_sem_conflito(
            campo, st.session_state.get(antes) or [], st.session_state[k] or []
        )

    st.pills(
        t.ROTULOS[campo],
        list(opcoes),
        selection_mode="multi",
        format_func=opcoes.__getitem__,
        on_change=_sem_conflito,
        **W(campo),
    )
    st.session_state[antes] = list(st.session_state[k] or [])
    comum.erro(campo)


def _escolha(
    campo: str, opcoes: dict[str, str], rotulo: str | None = None, **opcional: Any
) -> None:
    rotulo = rotulo or t.ROTULOS[campo]
    st.segmented_control(rotulo, list(opcoes), format_func=opcoes.__getitem__, **opcional)
    comum.erro(opcional.get("key", chave(campo)).removeprefix("q."))


def _radio(campo: str, opcoes: dict[str, str], legendas: dict[str, str] | None = None) -> None:
    st.radio(
        t.ROTULOS[campo],
        list(opcoes),
        index=None,
        format_func=opcoes.__getitem__,
        captions=[legendas[o] for o in opcoes] if legendas else None,
        width="stretch",
        **W(campo),
    )
    comum.erro(campo)


def _numero(campo: str) -> None:
    """Só números inteiros: não se pede mais rigor a quem responde (a cintura 113 chega).

    A caixa começa vazia; as setas +/− funcionam assim que se escreve um número.
    """
    st.number_input(
        t.ROTULOS[campo],
        value=None,
        step=1,
        min_value=0,
        placeholder=t.ESCREVER_NUMERO,
        **W(campo),
    )
    comum.erro(campo)


def _espirituosas() -> None:
    """Lista em vez de caixa de número: assim aparece «0,5» com vírgula, como em Portugal."""
    campo = "espirituosas_dl_dia"
    st.selectbox(
        t.ROTULOS[campo],
        ESPIRITUOSAS_DL,
        index=None,
        format_func=lambda dl: numero(dl) + t.UNIDADES[campo],
        placeholder=t.ESCOLHER,
        **W(campo),
    )
    comum.erro(campo)


def _texto(campo: str, maximo: int = 200) -> None:
    st.text_input(t.ROTULOS[campo], max_chars=maximo, placeholder=t.AJUDA_TEXTO_LIVRE, **W(campo))
    comum.erro(campo)


def rotulos_consentimento(ambiente: str) -> dict[str, str]:
    """Os rótulos do passo 0; em produção, o de saúde nomeia o fornecedor de IA."""
    rotulos = dict(t.ROTULOS_CONSENTIMENTO)
    if ambiente == "producao":
        rotulos["consentimento_saude"] = t.CONSENTIMENTO_SAUDE_PRODUCAO
    return rotulos


# ---------------------------------------------------------------- Passos


@st.dialog(t.POLITICA_TITULO, width="large")
def _politica() -> None:
    """A política por cima do questionário: na app instalada, abrir a página fazia perder
    o caminho de volta (28/11/2026)."""
    st.markdown(privacidade())
    if st.button(t.POLITICA_FECHAR, type="primary", width="stretch", key="fechar_politica"):
        st.rerun()


def _politica_vista() -> bool:
    # Sem sessão (só ao importar o módulo nos testes), não há conta para consultar.
    if not st.session_state.get(POLITICA_VISTA) and sessao.UTILIZADOR in st.session_state:
        with sessao.fabrica().begin() as s:
            st.session_state[POLITICA_VISTA] = repositorios.aceitou_privacidade(
                s, sessao.utilizador_id(), t.VERSAO_CONSENTIMENTO
            )
    # O botão já conta nesta execução: a caixa fica logo disponível.
    if st.session_state.get(ABRIR_POLITICA):
        st.session_state[POLITICA_VISTA] = True
    return bool(st.session_state.get(POLITICA_VISTA))


def _consentimento(campo: str, rotulo: str, *, bloqueada: bool = False) -> None:
    """Só o quadrado se marca (28/11/2026): o texto ao lado não, para não marcar sem
    querer."""
    with st.container(
        key=f"consentimento_{campo}", horizontal=True, gap="small", vertical_alignment="top"
    ):
        st.checkbox(rotulo, label_visibility="collapsed", disabled=bloqueada, **W(campo))
        st.markdown(rotulo)


def passo_0() -> None:
    st.write(t.BOAS_VINDAS)
    vista = _politica_vista()
    for campo, rotulo in rotulos_consentimento(obter_configuracao().ambiente).items():
        _consentimento(campo, rotulo, bloqueada=campo == "aceita_termos" and not vista)
        if campo == "aceita_termos":
            if st.button(
                t.POLITICA_ABRIR, type="tertiary", icon=":material/policy:", key=ABRIR_POLITICA
            ):
                _politica()
            if not vista:
                st.caption(t.POLITICA_PRIMEIRO)
        comum.erro(campo)


def passo_1() -> None:
    _escolha("sexo", t.SEXO, **W("sexo"))
    _numero("idade")
    _numero("altura_cm")
    _numero("peso_kg")
    _numero("sono_horas")
    _numero("cintura_cm")
    st.caption(t.AJUDA_CINTURA)
    _radio("atividade_atual", t.ATIVIDADE, t.ATIVIDADE_DESCRICAO)


def _imc() -> None:
    r = comum.respostas()
    if r.get("peso_kg") and r.get("altura_cm"):
        imc, classe = imc_com_classe(r["peso_kg"], r["altura_cm"])
        st.info(t.IMC_CONTEXTO[classe], title=t.IMC_TITULO.format(imc=numero(imc)))
        st.caption(t.IMC_NOTA)


def passo_2a() -> None:
    _imc()
    _pills("condicoes", t.CONDICOES)
    r = comum.respostas()
    for c in controladas_aplicaveis(r):
        rotulo = t.CONTROLADA.format(condicao=t.CONDICOES[c])
        _escolha(
            "condicoes_controladas",
            {"sim": t.SIM, "nao": t.NAO},
            rotulo,
            **W("condicoes_controladas", c),
        )
    if "osteoporose" in r["condicoes"]:
        _escolha("osteoporose_risco", t.SIM_NAO_NAO_SEI, **W("osteoporose_risco"))
    if "dor_articular_persistente" in r["condicoes"]:
        _pills("dor_articular_zonas", t.ARTICULACOES)
        if "outra" in (r.get("dor_articular_zonas") or []):
            _texto("dor_articular_outra")
    if "outra" in r["condicoes"]:
        _texto("condicoes_outras")
    _escolha("medicacao_afeta_fc", t.SIM_NAO_NAO_SEI, **W("medicacao_afeta_fc"))
    _texto("medicacao_notas")


def passo_2b() -> None:
    _pills("limitacoes", t.LIMITACOES)
    r = comum.respostas()
    com_gravidade = limitacoes_com_gravidade(r)
    if com_gravidade:
        st.caption(t.GRAVIDADE_AJUDA)
    for x in com_gravidade:
        rotulo = t.GRAVIDADE_PERGUNTA.format(limitacao=t.LIMITACOES[x])
        _escolha("limitacoes_gravidade", t.GRAVIDADE, rotulo, **W("limitacoes_gravidade", x))
    if "outra" in r["limitacoes"]:
        _texto("limitacoes_outra")


def passo_3() -> None:
    _pills("equipamento", t.EQUIPAMENTO)
    if "halteres" in comum.respostas()["equipamento"]:
        _numero("halteres_kg")
    _pills("dias_treino", t.DIAS_TREINO)
    st.caption(t.DIAS_TREINO_RECOMENDACAO)
    minutos = {m: t.MINUTOS.format(n=m) for m in (15, 20, 30, 45, 60)}
    _escolha("minutos_dia", minutos, **W("minutos_dia"))
    _pills("preferencias", t.PREFERENCIAS)
    _escolha("ginasio", t.GINASIO, **W("ginasio"))
    if comum.respostas().get("ginasio") is True:
        _pills("ginasio_atividades", t.ATIVIDADES_GINASIO)
        _pills("ginasio_dias", t.DIAS_TREINO)
        _escolha("ginasio_minutos", t.GINASIO_MINUTOS, **W("ginasio_minutos"))
        st.caption(t.GINASIO_AJUDA)


def passo_4a() -> None:
    st.write(t.REFEICOES_INTRO)
    rotulos = carregar_avisos().rotulos.refeicoes
    for x in REFEICOES:
        with st.container(border=True):
            st.checkbox(
                f"**{rotulos[x]}** — {t.FACO_REFEICAO.lower()}",
                width="stretch",
                **W("refeicoes_faz", x),
            )
            if st.session_state[chave("refeicoes_faz", x)]:
                st.text_input(t.O_QUE_COME, max_chars=150, **W("refeicoes", x))
                comum.erro(f"refeicoes.{x}")
    _pills("restricoes_alimentares", t.RESTRICOES)
    if "outra" in comum.respostas()["restricoes_alimentares"]:
        _texto("restricoes_outra")


def passo_4b() -> None:
    _radio("agua_litros", t.AGUA)
    _radio("bebidas_acucaradas_litros", t.BEBIDAS_ACUCARADAS)
    _escolha("vinho_copos_dia", t.VINHO, **W("vinho_copos_dia"))
    _espirituosas()
    _escolha("pao_por_dia", t.PAO, **W("pao_por_dia"))
    _escolha("doces_por_semana", t.DOCES, **W("doces_por_semana"))


def passo_5() -> None:
    st.info(t.PROGRAMA_16_SEMANAS, icon=":material/calendar_month:")
    _numero("peso_alvo_kg")
    for aviso in avisos_passo_objetivo(comum.respostas()):
        st.warning(aviso, icon=":material/info:")
    _numero("cintura_alvo_cm")
    st.radio(
        t.ROTULOS["objetivo_muscular"],
        list(t.OBJETIVO_MUSCULAR),
        index=None,
        format_func=t.OBJETIVO_MUSCULAR.__getitem__,
        width="stretch",
        **W(OBJETIVO_TIPO),
    )
    if st.session_state[chave(OBJETIVO_TIPO)] == "kg":
        st.number_input(
            t.OBJETIVO_MUSCULAR_KG,
            value=None,
            step=1,
            min_value=0,
            placeholder=t.ESCREVER_NUMERO,
            **W(OBJETIVO_KG),
        )
    st.caption(t.NOTA_GANHO_MUSCULAR)
    comum.erro("objetivo_muscular")
    _radio("intensidade_pedida", t.INTENSIDADE, t.INTENSIDADE_DESCRICAO)
    st.caption(t.INTENSIDADE_NOTA)


def passo_6() -> None:
    st.toggle(t.ROTULOS["acompanhamento_ativo"], **W("acompanhamento_ativo"))
    if st.session_state[chave("acompanhamento_ativo")]:
        _escolha("frequencia_registo", t.FREQUENCIA, **W("frequencia_registo"))
        st.toggle(t.ROTULOS["lembretes_email"], **W("lembretes_email"))
    st.caption(t.ACOMPANHAMENTO_NOTA)


# ---------------------------------------------------------------- Passo 7


def _valor(campo: str, valor: Any) -> str:
    opcoes = t.OPCOES.get(campo)
    if isinstance(valor, list):
        return ", ".join(opcoes[v] if opcoes else str(v) for v in valor) or t.SEM_RESPOSTA
    if isinstance(valor, bool):
        return t.SIM if valor else t.NAO
    if opcoes and valor in opcoes:
        return opcoes[valor]
    if isinstance(valor, float | int):
        return numero(valor) + t.UNIDADES.get(campo, "")
    return str(valor) if valor not in (None, "") else t.SEM_RESPOSTA


def _rotulo(campo: str) -> str:
    return t.ROTULOS_RESUMO.get(campo, t.ROTULOS[campo])


def _linhas(q: Questionario, passo: str) -> list[str]:
    dados = q.model_dump(mode="json")
    linhas = []
    for campo in CAMPOS[passo]:
        valor = dados[campo]
        if valor in (None, "", [], {}):
            continue
        if campo == "refeicoes":
            rotulos = carregar_avisos().rotulos.refeicoes
            linhas += [f"**{rotulos[x]}:** {texto}" for x, texto in valor.items() if texto]
        elif campo == "condicoes_controladas":
            linhas += [
                f"**{t.CONTROLADA_RESUMO.format(condicao=t.CONDICOES[c])}:** {_valor(campo, v)}"
                for c, v in valor.items()
            ]
        elif campo == "limitacoes_gravidade":
            linhas += [f"**{t.LIMITACOES[x]}:** {t.GRAVIDADE[g]}" for x, g in valor.items()]
        elif campo == "objetivo_muscular":
            texto = (
                t.OBJETIVO_MUSCULAR[FORCA_TONUS] if valor == FORCA_TONUS else _valor(campo, valor)
            )
            linhas.append(f"**{_rotulo(campo)}:** {texto}")
        else:
            linhas.append(f"**{_rotulo(campo)}:** {_valor(campo, valor)}")
    return linhas


def _revisao(q: Questionario) -> None:
    st.write(t.REVISAO_INTRO)
    for secao, passos in t.RESUMO_SECOES.items():
        with st.container(border=True):
            st.subheader(t.TITULOS_RESUMO[secao])
            st.markdown("\n".join(f"- {linha}" for p in passos for linha in _linhas(q, p)))
            st.button(
                t.ALTERAR,
                key=f"alterar_{secao}",
                icon=":material/edit:",
                on_click=_ir_para,
                args=(secao,),
            )


def _decisoes(q: Questionario) -> bool:
    d = decisoes_estrategia(gerar_estrategia(q), q)
    st.header(t.DECISOES_TITULO)
    st.write(t.DECISOES_INTRO)
    with st.container(border=True):
        linhas = [t.MODO[d.modo]]
        linhas += [f"  - {m}" for m in d.motivos]
        if d.intensidade_efetiva is not None:
            efetiva = t.INTENSIDADE[d.intensidade_efetiva]
            pedida = t.INTENSIDADE[d.intensidade_pedida]
            if d.intensidade_efetiva == d.intensidade_pedida:
                linhas.append(t.INTENSIDADE_IGUAL.format(efetiva=efetiva))
            else:
                linhas.append(t.INTENSIDADE_DECISAO.format(efetiva=efetiva, pedida=pedida))
                if d.explicacao_intensidade:
                    linhas.append(f"  - {d.explicacao_intensidade}")
        if d.semana_objetivo is None:
            linhas.append(t.OBJETIVO_SEM_PERDA)
        elif d.objetivo_realista:
            linhas.append(t.OBJETIVO_REALISTA.format(alvo=numero(d.peso_alvo_kg)))
        else:
            linhas.append(
                t.OBJETIVO_AJUSTADO.format(
                    alvo_16=numero(d.alvo_semana_16_kg or 0),
                    alvo=numero(d.peso_alvo_kg),
                    semana=d.semana_objetivo,
                )
            )
        if d.modulo_gordura_visceral:
            linhas.append(t.MODULO_VISCERAL)
        if not d.usar_frequencia_cardiaca:
            linhas.append(t.ESFORCO_PERCEBIDO)
        if d.sessoes_curtas:
            linhas.append(t.SESSOES_CURTAS)
        if d.caminhada_diaria_extra:
            linhas.append(t.CAMINHADA_EXTRA)
        st.markdown("\n".join(f"- {x}" if not x.startswith("  ") else x for x in linhas))
    if d.avisos_condicionais or d.avisos_obrigatorios:
        with st.expander(t.AVISOS_TITULO, expanded=True, icon=":material/health_and_safety:"):
            st.markdown(
                "\n".join(f"- {a}" for a in (*d.avisos_obrigatorios, *d.avisos_condicionais))
            )
    return d.pode_gerar_plano


def _limite_atingido() -> str | None:
    """A mensagem do limite atingido (primeiro o do mês, depois o do dia), ou None.

    Se a base de dados falhar, não bloqueia.
    """
    config = obter_configuracao()
    por_mes, por_dia = config.vigoria_planos_por_mes, config.vigoria_planos_por_dia
    if (por_mes == 0 and por_dia == 0) or sessao.e_admin():
        return None
    agora = datetime.now(UTC)
    try:
        with sessao.fabrica().begin() as s:
            uid = sessao.utilizador_id()
            no_mes = repositorios.geracoes_desde(s, uid, inicio_do_mes(agora))
            hoje = repositorios.geracoes_desde(s, uid, inicio_do_dia(agora))
    except Exception as e:  # sem o conteúdo: só o tipo do erro
        registo.warning("limite de planos não verificado: %s", type(e).__name__)
        return None
    if not pode_gerar(no_mes, por_mes):
        return t.LIMITE_MENSAL.format(n=por_mes)
    if not pode_gerar(hoje, por_dia):
        return t.LIMITE_DIARIO.format(n=por_dia)
    return None


def _registar_pedido() -> None:
    """Conta o pedido para o limite de hoje (mesmo que a geração falhe depois)."""
    try:
        with sessao.fabrica().begin() as s:
            repositorios.registar_geracao(s, sessao.utilizador_id(), datetime.now(UTC))
    except Exception as e:
        registo.warning("pedido de plano não registado: %s", type(e).__name__)


def _gerar(q: Questionario) -> None:
    if _limite_atingido():  # por exemplo, dois separadores abertos
        st.session_state[A_GERAR] = False
        st.rerun()
    _registar_pedido()
    resultado = None
    aviso = st.empty()  # «pode demorar um minuto»: à espera da vez ou depois de um 429

    def avisar() -> None:
        aviso.info(t.A_ESPERA, icon=":material/hourglass_top:")

    with st.spinner(t.A_PREPARAR):
        try:
            with vez_na_fila(ao_esperar=avisar), aviso_de_espera(avisar):
                resultado = gerar_plano_verificado(q, criar_provedor())
        except Exception as e:  # a mensagem ao utilizador nunca tem detalhes técnicos
            registo.warning("geração falhou: %s", type(e).__name__)
            st.session_state[ERRO_GERACAO] = classificar_erro(e)
        finally:
            st.session_state[A_GERAR] = False
    if resultado is not None:
        st.session_state[comum.RESULTADO] = _guardar(q, resultado)
        st.switch_page(comum.PAGINA_PLANO)
    st.rerun()


def _guardar(q: Questionario, resultado: ResultadoPipeline) -> repositorios.PlanoDaConta:
    """Consentimentos, respostas e plano na conta, numa só transação (só depois de gerar)."""
    uid = sessao.utilizador_id()
    st.session_state.pop(comum.ERRO_GUARDAR, None)
    try:
        with sessao.fabrica().begin() as s:
            repositorios.guardar_consentimentos(s, uid, t.VERSAO_CONSENTIMENTO)
            qid = repositorios.guardar_questionario(s, uid, q)
            return repositorios.guardar_plano(
                s, uid, qid, resultado.plano, resultado.estrategia, resultado.modelo
            )
    except Exception as e:  # sem o conteúdo: só o tipo do erro
        registo.error("plano não guardado: %s", type(e).__name__)
        st.session_state[comum.ERRO_GUARDAR] = True
        return repositorios.PlanoDaConta(
            id=0,
            criado_em=datetime.now(UTC),
            plano=resultado.plano,
            estrategia=resultado.estrategia,
            idade=q.idade,
            peso_kg=q.peso_kg,
        )


def _a_preparar() -> None:
    """Ecrã de espera enquanto o plano é gerado (passo 7, depois de «Gerar o meu plano»)."""
    # Fotografia vertical: ao lado da mensagem no computador; por baixo dela no telemóvel
    # (a mensagem vem primeiro). Desenhada antes de gerar, para se ver durante a espera.
    mensagem, foto = st.columns([3, 2], gap="large", vertical_alignment="center")
    with foto:
        componentes.fotografia(
            "questionario_fim", t.ALT_FOTO_FIM, marcador=False, largura_maxima=320
        )
    with mensagem:
        _gerar(montar_questionario(comum.respostas()))


def passo_7() -> None:
    q = montar_questionario(comum.respostas())
    if erro_geracao := st.session_state.get(ERRO_GERACAO):
        st.error(t.ERROS_GERACAO[erro_geracao], title=t.ERRO_GERACAO_TITULO)
    _revisao(q)
    pode = _decisoes(q)  # desenha as decisões: chamar uma só vez
    limite = _limite_atingido() if pode else None
    if limite:
        st.warning(limite, icon=":material/event_busy:")
    elif pode:
        st.button(
            t.GERAR,
            type="primary",
            icon=":material/auto_awesome:",
            width="stretch",
            on_click=_pedir_geracao,
        )
    else:
        st.error(t.NAO_PODE_GERAR)
    if comum.RESULTADO in st.session_state:
        st.page_link(comum.PAGINA_PLANO, label=t.VER_PLANO, icon=":material/description:")


PASSOS_DESENHO = {
    "0": passo_0,
    "1": passo_1,
    "2a": passo_2a,
    "2b": passo_2b,
    "3": passo_3,
    "4a": passo_4a,
    "4b": passo_4b,
    "5": passo_5,
    "6": passo_6,
    "7": passo_7,
}

# ---------------------------------------------------------------- Página

# O Streamlit mantém a posição do ecrã entre execuções: sem isto, o passo seguinte abria
# a meio. Só volta ao topo quando o passo muda (não a cada «+» ou opção escolhida).
_TOPO = """<script>
(() => {
  const passo = "%s";
  if (window.vigoriaPasso === passo) return;
  window.vigoriaPasso = passo;
  const subir = () => {
    window.scrollTo(0, 0);
    document
      .querySelectorAll('[data-testid="stMain"], [data-testid="stAppViewContainer"]')
      .forEach((e) => e.scrollTo(0, 0));
  };
  subir();
  setTimeout(subir, 150);
})();
</script>"""


def _ir_ao_topo(passo: str) -> None:
    st.html(_TOPO % passo, unsafe_allow_javascript=True)


if obter_configuracao().ambiente == "local":
    with st.sidebar:
        st.button(t.PREENCHER_PERSONA, help=t.PREENCHER_PERSONA_AJUDA, on_click=_preencher_persona)


if st.session_state.get(comum.TERMINADO_GRAVIDEZ):
    st.title(t.GRAVIDEZ_TITULO)
    st.info(avisos_motor.GRAVIDEZ, icon=":material/pregnant_woman:")
    st.caption(t.GRAVIDEZ_NADA_GUARDADO)
    st.button(t.VOLTAR_INICIO, width="stretch", on_click=_recomecar)
    comum.parar()

passo = st.session_state[comum.PASSO]
indice = PASSOS.index(passo)
a_gerar = passo == "7" and bool(st.session_state.get(A_GERAR))
# Ao gerar, volta também ao topo: o botão está no fundo da revisão e a espera fica em cima.
_ir_ao_topo(f"{passo}-a-gerar" if a_gerar else passo)
# No telemóvel, a barra de navegação dá lugar a «Anterior / Seguinte»: a saída fica no topo
# (maqueta Questionario). No computador, o topo tem a navegação e esta ligação esconde-se.
with st.container(key="questionario_voltar"):
    st.page_link(comum.PAGINA_INICIO, label=t.VOLTAR_INICIO, icon=":material/arrow_back:")
st.html(
    componentes.cabecalho_passo(
        ICONES_PASSOS[passo],
        t.PASSO_DE.format(n=indice + 1, total=len(PASSOS)),
        t.TITULOS[passo],
        indice,
        len(PASSOS),
    )
)
if st.session_state.get(comum.ERROS):
    st.error(t.ERROS_NO_PASSO, icon=":material/error:")

if a_gerar:
    # Com este bloco na página, o CSS (estilos.css) esconde a revisão que o Streamlit guarda,
    # esbatida, até a geração acabar (10 a 60 s com a LLM real).
    with st.container(key="a_preparar"):
        _a_preparar()
else:
    # Contentor com chave: o CSS das escolhas em cartões (estilos.css) só se aplica aqui.
    with st.container(key="questionario"):
        PASSOS_DESENHO[passo]()

    # No telemóvel, «Anterior / Seguinte» ficam fixos no fundo do ecrã (estilos.css), exceto no
    # passo 7, onde a ação principal é «Gerar o meu plano», no fim da revisão.
    fixa = "navegacao_fixa" if passo != "7" else "navegacao"
    with st.container(horizontal=True, key=fixa):
        if indice > 0:
            st.button(t.ANTERIOR, icon=":material/arrow_back:", width="stretch", on_click=_anterior)
        # No primeiro ecrã não há passo anterior: «Anterior» volta à página de início.
        elif st.button(t.ANTERIOR, icon=":material/arrow_back:", width="stretch"):
            st.switch_page(comum.PAGINA_INICIO)
        if passo != "7":
            st.button(
                t.SEGUINTE,
                type="primary",
                icon=":material/arrow_forward:",
                icon_position="right",
                width="stretch",
                on_click=_seguinte,
            )
