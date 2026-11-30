"""Páginas com conta (Fase 6), sem browser (AppTest) e sem Auth0: utilizador local fictício
(VIGORIA_UTILIZADOR_LOCAL=1, só AMBIENTE=local) e uma base SQLite nova por teste."""

import logging
from datetime import timedelta
from pathlib import Path

import pytest
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError
from streamlit.testing.v1 import AppTest

from paginas import comum, sessao
from paginas import textos as t
from vigoria import config
from vigoria.config import obter_configuracao
from vigoria.contas.entrada import AVISO_LISTA_VAZIA
from vigoria.dados.bd import criar_motor, fabrica_sessoes, migrar
from vigoria.dados.tabelas import (
    PlanoGuardado,
    QuestionarioGuardado,
    RegistoProgresso,
    Utilizador,
)
from vigoria.interface.estado import chave, para_estado
from vigoria.interface.passos import respostas_de_questionario
from vigoria.llm import escolha
from vigoria.llm.simulado import ProvedorSimulado
from vigoria.modelos.questionario import FrequenciaRegisto, Questionario

RAIZ = Path(__file__).resolve().parents[1]
APP = str(RAIZ / "app.py")
QUESTIONARIO = "paginas/questionario.py"
CONTA = "paginas/conta.py"
NOTAS = "Tomo bisoprolol; ligue-me para o 912 345 678 ou escreva para ana.silva@exemplo.pt"


@pytest.fixture
def bd(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> str:
    url = f"sqlite:///{tmp_path / 'vigoria.db'}"
    monkeypatch.setenv("VIGORIA_PROVEDOR_LLM", "simulado")
    monkeypatch.setenv("VIGORIA_PROVEDOR_RESERVA", "")
    monkeypatch.setenv("AMBIENTE", "local")
    monkeypatch.setenv("VIGORIA_UTILIZADOR_LOCAL", "1")
    monkeypatch.setenv("DATABASE_URL", url)
    obter_configuracao.cache_clear()
    yield url
    obter_configuracao.cache_clear()


def _contar(url: str, tabela: type) -> int:
    motor = criar_motor(url)
    migrar(motor)  # sem sessão iniciada, a app nem cria a base
    with motor.connect() as ligacao:
        n = ligacao.scalar(select(func.count()).select_from(tabela))
    motor.dispose()
    return int(n or 0)


def _botao(at: AppTest, rotulo: str):  # type: ignore[no-untyped-def]
    return next(b for b in at.button if b.label == rotulo)


def _gerar(at: AppTest, **alteracoes: object) -> None:
    at.switch_page(QUESTIONARIO).run()
    q = Questionario.model_validate_json(
        (RAIZ / "exemplos" / "persona_teste.json").read_text("utf-8")
    )
    for k, v in para_estado(respostas_de_questionario(q) | alteracoes).items():
        at.session_state[k] = v
    at.session_state["passo"] = "7"
    at.run()
    _botao(at, "Gerar o meu plano").click().run(timeout=60)
    assert not at.exception


def _nova_sessao() -> AppTest:
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    return at


# ---------------------------------------------------------------- Sem sessão


def test_sem_sessao_so_paginas_publicas(bd: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VIGORIA_UTILIZADOR_LOCAL", "0")
    # Sem login configurado, mesmo que exista um .streamlit/secrets.toml local.
    monkeypatch.setattr(config, "obter_auth0", lambda: None)
    obter_configuracao.cache_clear()
    at = _nova_sessao()
    assert sessao.UTILIZADOR not in at.session_state
    rotulos = [b.label for b in at.button]
    assert "Entrar ou criar conta" in rotulos
    assert "Começar o questionário" not in rotulos
    _botao(at, "Entrar ou criar conta").click().run()
    assert any("não está configurada" in e.value for e in at.error)
    assert _contar(bd, Utilizador) == 0


def test_base_de_dados_indisponivel_mostra_mensagem_em_vez_de_rodar(
    bd: str, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def falha() -> None:
        raise OperationalError("SELECT 1", {}, ConnectionError("timeout"))

    monkeypatch.setattr(sessao, "entrar", falha)
    with caplog.at_level(logging.WARNING):
        at = _nova_sessao()
    assert any("Não foi possível ligar à base de dados" in e.value for e in at.error)
    assert "Tentar de novo" in [b.label for b in at.button]
    assert "Começar o questionário" not in [b.label for b in at.button]
    assert "base de dados indisponível: ConnectionError" in caplog.text


CONVIDADA = sessao.Identidade(sub="auth0|ana", email="ana@exemplo.pt", email_verificado=True)


def _com_conta(
    monkeypatch: pytest.MonkeyPatch, lista: str, acesso: str, ambiente: str = "local"
) -> None:
    """Uma pessoa já entrada no Auth0 (não o utilizador fictício), com este modo de acesso."""
    monkeypatch.setenv("AMBIENTE", ambiente)
    if ambiente != "local":
        # O simulado só é aceite em local; o Gemini, em produção, só pago (config.py).
        monkeypatch.setenv("VIGORIA_PROVEDOR_LLM", "groq")
        monkeypatch.setenv("VIGORIA_PROVEDOR_RESERVA", "")
    monkeypatch.setenv("VIGORIA_UTILIZADOR_LOCAL", "0")
    monkeypatch.setenv("VIGORIA_ACESSO", acesso)
    monkeypatch.setenv("VIGORIA_EMAILS_PERMITIDOS", lista)
    monkeypatch.setattr(sessao, "identidade", lambda: CONVIDADA)
    obter_configuracao.cache_clear()


def _so_ve_o_convite(at: AppTest) -> bool:
    return any("apenas por convite" in i.value for i in at.info) and [
        b.label for b in at.button
    ] == ["Terminar sessão"]


def test_fora_da_lista_de_convidados_so_ve_a_mensagem(
    bd: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    _com_conta(monkeypatch, "rui@exemplo.pt, ze@exemplo.pt", "convidados")
    at = _nova_sessao()
    assert _so_ve_o_convite(at)
    # Nem o Início por baixo: o único html é o dos estilos.
    html = "\n".join(h.proto.body for h in at.get("html"))
    assert "Como funciona" not in html and 'class="v-promessa"' not in html
    assert sessao.UTILIZADOR not in at.session_state
    assert _contar(bd, Utilizador) == 0  # sem registo na base de dados
    at.switch_page(QUESTIONARIO).run()
    assert [b.label for b in at.button] == ["Terminar sessão"]
    assert _contar(bd, Utilizador) == 0


@pytest.mark.parametrize("ambiente", ["local", "producao"])
def test_na_lista_de_convidados_entra_sem_ligar_a_maiusculas(
    bd: str, monkeypatch: pytest.MonkeyPatch, ambiente: str
) -> None:
    _com_conta(monkeypatch, "rui@exemplo.pt; ANA@Exemplo.pt ", "convidados", ambiente)
    at = _nova_sessao()
    assert not any("apenas por convite" in i.value for i in at.info)
    assert "Começar o questionário" in [b.label for b in at.button]
    assert _contar(bd, Utilizador) == 1


# «Em falta» lê-se como vazia (test_config); aqui não se depende do .env local.
@pytest.mark.parametrize("ambiente", ["local", "producao"])
@pytest.mark.parametrize("lista", ["", " , "])
def test_por_convite_sem_lista_ninguem_entra_e_avisa(
    bd: str,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    lista: str,
    ambiente: str,
) -> None:
    _com_conta(monkeypatch, lista, "convidados", ambiente)
    with caplog.at_level(logging.WARNING):
        at = _nova_sessao()
    assert _so_ve_o_convite(at)
    assert _contar(bd, Utilizador) == 0
    assert AVISO_LISTA_VAZIA in caplog.text
    assert CONVIDADA.email not in caplog.text


@pytest.mark.parametrize("lista", ["", "rui@exemplo.pt"])
def test_acesso_aberto_entra_quem_tem_conta(
    bd: str, monkeypatch: pytest.MonkeyPatch, lista: str
) -> None:
    _com_conta(monkeypatch, lista, "aberto")
    at = _nova_sessao()
    assert not any("apenas por convite" in i.value for i in at.info)
    assert "Começar o questionário" in [b.label for b in at.button]
    assert _contar(bd, Utilizador) == 1


def test_acesso_aberto_com_email_por_verificar_nao_entra(
    bd: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    _com_conta(monkeypatch, "", "aberto")
    por_verificar = CONVIDADA.model_copy(update={"email_verificado": False})
    monkeypatch.setattr(sessao, "identidade", lambda: por_verificar)
    at = _nova_sessao()
    assert "Começar o questionário" not in [b.label for b in at.button]
    assert _contar(bd, Utilizador) == 0


@pytest.mark.parametrize("lista", ["", "rui@exemplo.pt"])
def test_utilizador_ficticio_entra_sempre(
    bd: str, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, lista: str
) -> None:
    monkeypatch.setenv("VIGORIA_ACESSO", "convidados")
    monkeypatch.setenv("VIGORIA_EMAILS_PERMITIDOS", lista)
    obter_configuracao.cache_clear()
    with caplog.at_level(logging.WARNING):
        at = _nova_sessao()
    assert "Começar o questionário" in [b.label for b in at.button]
    assert _contar(bd, Utilizador) == 1
    assert AVISO_LISTA_VAZIA not in caplog.text


# ---------------------------------------------------------------- Guardar e voltar


def test_plano_fica_guardado_e_volta_numa_nova_sessao(bd: str) -> None:
    at = _nova_sessao()
    assert _contar(bd, Utilizador) == 1  # conta criada no primeiro login
    _gerar(at)
    guardado = at.session_state["resultado"]
    assert _contar(bd, PlanoGuardado) == 1
    assert _contar(bd, QuestionarioGuardado) == 1

    outra = _nova_sessao()
    assert outra.session_state["resultado"].id == guardado.id
    assert outra.session_state["resultado"].plano == guardado.plano
    outra.switch_page("paginas/plano.py").run()
    assert not outra.exception
    assert any("guardado na sua conta" in c.value for c in outra.caption)
    assert _contar(bd, PlanoGuardado) == 1  # não gerou de novo
    # Respostas preenchidas com as últimas; consentimentos por marcar.
    q = Questionario.model_validate_json(
        (RAIZ / "exemplos" / "persona_teste.json").read_text("utf-8")
    )
    assert outra.session_state[chave("idade")] == q.idade
    for campo in ("aceita_termos", "consentimento_saude", "confirma_maior_idade"):
        assert outra.session_state[chave(campo)] is False
    # Já aceitou a política nesta versão: não tem de a abrir outra vez (28/11/2026).
    outra.session_state["passo"] = "0"
    outra.switch_page(QUESTIONARIO).run()
    assert not outra.checkbox(key=chave("aceita_termos")).disabled


# ---------------------------------------------------------------- A minha conta


def test_conta_lista_planos_e_exporta(bd: str) -> None:
    at = _nova_sessao()
    _gerar(at)
    at.switch_page(CONTA).run()
    assert not at.exception
    assert any("local@vigoria.invalid" in m.value for m in at.markdown)
    assert any(m.value.startswith("Plano de ") for m in at.markdown)
    assert _botao(at, "Aberto").disabled  # o plano que se está a ver
    rotulos = [d.proto.label for d in at.get("download_button")]
    assert rotulos == [
        "Descarregar o plano (PDF)",
        "Descarregar os meus dados (formato técnico, JSON)",
    ]


def test_plano_tem_o_botao_do_pdf(bd: str) -> None:
    at = _nova_sessao()
    _gerar(at)
    at.switch_page("paginas/plano.py").run()
    assert not at.exception
    (botao,) = at.get("download_button")
    assert botao.proto.label == "Descarregar o plano (PDF)"


def test_pdf_de_um_plano_da_conta_so_para_o_dono(bd: str) -> None:
    at = _nova_sessao()
    _gerar(at)
    plano_id = at.session_state["resultado"].id
    motor = criar_motor(bd)
    fabrica = fabrica_sessoes(motor)
    uid = at.session_state[sessao.UTILIZADOR][1]
    assert comum._pdf_guardado(fabrica, uid, plano_id).startswith(b"%PDF-")
    assert comum._pdf_guardado(fabrica, uid + 1, plano_id) == b""  # outro utilizador: nada
    motor.dispose()


def test_apagar_plano_pede_confirmacao_e_abre_o_anterior(bd: str) -> None:
    at = _nova_sessao()
    _gerar(at)
    primeiro = at.session_state["resultado"].id
    _gerar(at)
    segundo = at.session_state["resultado"].id
    at.switch_page(CONTA).run()
    at.button(key=f"apagar_{segundo}").click().run()
    assert _contar(bd, PlanoGuardado) == 2  # ainda só pediu
    at.button(key=f"apagar_nao_{segundo}").click().run()
    assert not [b for b in at.button if b.key == f"apagar_sim_{segundo}"]
    at.button(key=f"apagar_{segundo}").click().run()
    at.button(key=f"apagar_sim_{segundo}").click().run()
    assert not at.exception
    assert _contar(bd, PlanoGuardado) == 1
    assert _contar(bd, QuestionarioGuardado) == 2  # as respostas ficam
    assert at.session_state["resultado"].id == primeiro  # o aberto passa a ser o anterior
    at.button(key=f"apagar_{primeiro}").click().run()
    at.button(key=f"apagar_sim_{primeiro}").click().run()
    assert _contar(bd, PlanoGuardado) == 0
    assert "resultado" not in at.session_state
    assert any("Ainda não tem planos" in c.value for c in at.caption)


def test_apagar_conta_exige_confirmacao_dupla_e_apaga_tudo(bd: str) -> None:
    at = _nova_sessao()
    _gerar(at)
    at.switch_page(CONTA).run()
    apagar = "Apagar a conta e os dados"
    assert _botao(at, apagar).disabled
    at.checkbox(key="conta_apagar_confirma").check().run()
    assert _botao(at, apagar).disabled  # falta escrever APAGAR
    at.text_input(key="conta_apagar_palavra").input("apagar").run()
    assert not _botao(at, apagar).disabled
    _botao(at, apagar).click().run()
    assert not at.exception
    for tabela in (Utilizador, QuestionarioGuardado, PlanoGuardado):
        assert _contar(bd, tabela) == 0
    assert any("foram apagados" in s.value for s in at.success)
    at.run()  # outra execução não volta a criar a conta
    assert _contar(bd, Utilizador) == 0


# ---------------------------------------------------------------- RGPD


class _Espiao(ProvedorSimulado):
    """Simulado que guarda o que seria enviado à LLM."""

    enviados: list[str] = []

    def gerar_json[M: BaseModel](self, sistema: str, pedido: str, schema: type[M]) -> M:
        _Espiao.enviados.append(sistema + pedido)
        return super().gerar_json(sistema, pedido, schema)


def test_llm_sem_identificadores_e_logs_sem_saude(
    bd: str, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    _Espiao.enviados = []
    monkeypatch.setattr(escolha, "criar_provedor", lambda *a, **k: _Espiao())
    at = _nova_sessao()
    with caplog.at_level(logging.DEBUG):
        _gerar(at, medicacao_notas=NOTAS)
    assert at.session_state["resultado"].id > 0
    (enviado,) = _Espiao.enviados
    assert "bisoprolol" in enviado  # o texto livre segue, já filtrado
    for proibido in (
        "912 345 678",  # filtro de contactos do gerador (Fase 4A)
        "ana.silva@exemplo.pt",
        sessao.UTILIZADOR_LOCAL.sub,  # identificadores da conta
        sessao.UTILIZADOR_LOCAL.email,
    ):
        assert proibido not in enviado
    for valor in ("bisoprolol", "912 345 678", "ana.silva", sessao.UTILIZADOR_LOCAL.email):
        assert valor not in caplog.text


# ---------------------------------------------------------------- O meu progresso

PROGRESSO = "paginas/progresso.py"


def _recuar_plano(at: AppTest, dias: int) -> None:
    """O plano aberto passa a ter sido criado há `dias` dias (na conta e na sessão)."""
    resultado = at.session_state["resultado"]
    criado_em = resultado.criado_em - timedelta(days=dias)
    motor = criar_motor(obter_configuracao().database_url)
    with fabrica_sessoes(motor).begin() as s:
        linha = s.get(PlanoGuardado, resultado.id)
        assert linha is not None
        linha.criado_em = criado_em
    motor.dispose()
    at.session_state["resultado"] = resultado.model_copy(update={"criado_em": criado_em})


def _com_plano_e_progresso(dias: int = 6) -> AppTest:
    """Com o plano criado há `dias` dias: por omissão, no último dia da semana 1, quando o
    registo dela já abriu (R18)."""
    at = _nova_sessao()
    _gerar(at)
    if dias:
        _recuar_plano(at, dias)
    at.switch_page(PROGRESSO).run()
    assert not at.exception
    return at


def _guardar_registo(at: AppTest, **campos: float) -> None:
    for sufixo, valor in campos.items():
        next(n for n in at.number_input if n.key.endswith(f"_{sufixo}")).set_value(valor)
    _botao(at, "Guardar o registo").click().run()
    assert not at.exception


def test_progresso_sem_plano_convida_ao_questionario(bd: str) -> None:
    at = _nova_sessao()
    at.switch_page(PROGRESSO).run()
    assert not at.exception
    assert any("responder ao questionário" in i.value for i in at.info)
    assert not at.number_input


def test_progresso_regista_edita_e_apaga(bd: str) -> None:
    at = _com_plano_e_progresso()
    assert any("Está na semana 1 de 16" in m.value for m in at.markdown)
    assert any("Próximo marco: semana 4" in m.value for m in at.markdown)
    assert any("Registo da semana 1 por fazer" in h.proto.body for h in at.get("html"))

    _guardar_registo(at, peso=93.5, energia=7)
    motor = criar_motor(bd)
    assert _contar(bd, RegistoProgresso) == 1
    motor.dispose()
    assert any("Peso (kg): 93,5" in m.value for m in at.markdown)

    # Só um registo por período: sem formulário novo (a repetição é recusada em test_dados).
    assert t.REGISTAR_FEITO.format(periodo="para a semana 1") in [c.value for c in at.caption]
    assert not [b for b in at.button if b.label == "Guardar o registo"]

    at.button(key="editar_1").click().run()
    assert not at.exception
    next(n for n in at.number_input if n.key == "registo_1_peso").set_value(93.2)
    next(b for b in at.button if b.label == "Guardar o registo" and "registo_1" in b.key).click()
    at.run()
    assert any("Peso (kg): 93,2" in m.value for m in at.markdown)

    at.button(key="apagar_1").click().run()
    at.button(key="apagar_sim_1").click().run()
    assert not at.exception
    assert _contar(bd, RegistoProgresso) == 0


def test_plano_anterior_so_para_consulta(bd: str) -> None:
    """29/11/2026: só o plano mais recente aceita registos; os outros ficam em histórico."""
    at = _com_plano_e_progresso()
    _guardar_registo(at, peso=93.5)
    antigo = at.session_state["resultado"].id
    _gerar(at)
    novo = at.session_state["resultado"].id
    at.switch_page(CONTA).run()
    atuais = [m.value for m in at.markdown if t.CONTA_PLANO_ATUAL in m.value]
    assert len(atuais) == 1  # só o mais recente
    at.button(key=f"abrir_{antigo}").click().run()
    at.switch_page(PROGRESSO).run()
    assert not at.exception
    assert t.PROGRESSO_PLANO_ANTERIOR in [i.value for i in at.info]
    assert not at.number_input  # sem formulário
    assert any("Peso (kg): 93,5" in m.value for m in at.markdown)  # o histórico vê-se
    assert not [b for b in at.button if b.key in ("editar_1", "apagar_1")]
    # De volta ao plano atual (acabado de criar): sem a nota, e o registo abre daqui a 6 dias.
    at.switch_page(CONTA).run()
    at.button(key=f"abrir_{novo}").click().run()
    at.switch_page(PROGRESSO).run()
    assert t.PROGRESSO_PLANO_ANTERIOR not in [i.value for i in at.info]
    assert any(c.value.startswith("O registo da semana 1 abre a") for c in at.caption)


def test_plano_acabado_de_criar_ainda_sem_registo(bd: str) -> None:
    """R18 (29/11/2026): a semana 1 só se regista no último dia dela; até lá, sem cartão
    nem formulário, e a data em que abre."""
    at = _com_plano_e_progresso(dias=0)
    assert not any("por fazer" in h.proto.body for h in at.get("html"))
    assert not at.number_input
    abre = (comum.hoje() + timedelta(days=6)).strftime("%d/%m/%Y")
    assert t.REGISTAR_ABRE.format(periodo="da semana 1", data=abre) in [c.value for c in at.caption]


def test_registo_atrasado_propoe_o_ultimo_dia_da_semana_em_falta(bd: str) -> None:
    """Na semana 2 (por abrir), o formulário propõe a semana 1 em falta, com a data do prazo."""
    at = _com_plano_e_progresso(dias=8)
    data = next(d for d in at.date_input if d.key.endswith("_data"))
    assert data.value == comum.hoje() - timedelta(days=2)  # último dia da semana 1
    _guardar_registo(at, peso=93.5)
    assert _contar(bd, RegistoProgresso) == 1
    assert any("Semana 1" in m.value for m in at.markdown)
    assert not at.number_input  # a semana 2 ainda não abriu


def test_progresso_registo_vazio_nao_guarda(bd: str) -> None:
    at = _com_plano_e_progresso()
    _botao(at, "Guardar o registo").click().run()
    assert any("pelo menos um campo" in e.value for e in at.error)
    assert _contar(bd, RegistoProgresso) == 0


def test_progresso_desligado_sem_formulario_mas_com_os_registos(bd: str) -> None:
    at = _com_plano_e_progresso()
    _guardar_registo(at, peso=93.5)
    at.switch_page(CONTA).run()
    at.toggle(key="conta_acompanhamento_ativo").set_value(False).run()
    assert not at.exception
    at.switch_page(PROGRESSO).run()
    assert any("acompanhamento está desligado" in i.value for i in at.info)
    assert not at.number_input
    assert any("Peso (kg): 93,5" in m.value for m in at.markdown)


def test_conta_muda_a_frequencia_e_o_formulario_acompanha(bd: str) -> None:
    at = _com_plano_e_progresso(dias=27)  # último dia da semana 4: abertos a semana 4 e o bloco
    assert "Sessões feitas" in [n.label for n in at.number_input]
    at.switch_page(CONTA).run()
    at.radio(key="conta_frequencia").set_value(FrequenciaRegisto.A_CADA_4_SEMANAS).run()
    assert not at.exception
    at.switch_page(PROGRESSO).run()
    assert "Sessões feitas (numa semana normal)" in [n.label for n in at.number_input]


def test_o_plano_so_convida_a_responder_de_novo_na_semana_16(
    bd: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    at = _nova_sessao()
    _gerar(at)
    at.switch_page("paginas/plano.py").run()
    assert not any("Chegou à semana 16" in i.value for i in at.info)
    futuro = comum.hoje() + timedelta(days=7 * 15)
    monkeypatch.setattr(comum, "hoje", lambda: futuro)
    at.run()
    assert any("Chegou à semana 16" in i.value for i in at.info)


# ---------------------------------------------------------------- Ajuda (Fase 8B)


def _ligacao_ajuda(at: AppTest) -> str:
    """O tema da ligação «Como funciona?» da página (tem de haver exatamente uma)."""
    ligacoes = [p.proto for p in at.get("page_link") if p.proto.label == "Como funciona?"]
    assert len(ligacoes) == 1
    assert ligacoes[0].page.endswith("ajuda")
    return ligacoes[0].query_string


def test_progresso_e_conta_ligam_a_ajuda_no_tema_certo(bd: str) -> None:
    at = _com_plano_e_progresso()
    assert _ligacao_ajuda(at) == "tema=registo"
    at.switch_page(CONTA).run()
    assert not at.exception
    assert _ligacao_ajuda(at) == "tema=lembretes"
