"""Repositórios (dados/repositorios.py) com SQLite em memória, incluindo o isolamento:
o utilizador A nunca lê nem altera dados do utilizador B."""

import json
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from functools import cache
from importlib.resources import files
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from pydantic import SecretStr
from sqlalchemy import create_engine, func, inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from vigoria.contas.entrada import Identidade
from vigoria.dados import gestao
from vigoria.dados import repositorios as r
from vigoria.dados.bd import criar_motor, fabrica_sessoes, migrar
from vigoria.dados.tabelas import (
    Base,
    Consentimento,
    LembreteEnviado,
    PlanoGuardado,
    QuestionarioGuardado,
    RegistoProgresso,
    Utilizador,
)
from vigoria.llm.simulado import ProvedorSimulado
from vigoria.modelos.questionario import FrequenciaRegisto, Questionario
from vigoria.modelos.registo import ValoresRegisto
from vigoria.motor.pipeline import ResultadoPipeline, gerar_plano_verificado
from vigoria.notificacoes.cancelamento import cancelar_lembretes
from vigoria.notificacoes.token import EstadoToken, gerar_token
from vigoria.regras.lembretes import Lembrete

RAIZ = Path(__file__).resolve().parents[1]
A = Identidade(sub="auth0|aaa", email="a@exemplo.pt", email_verificado=True)
B = Identidade(sub="google-oauth2|bbb", email="b@exemplo.pt", email_verificado=True)


@cache
def _questionario() -> Questionario:
    return Questionario.model_validate_json(
        (RAIZ / "exemplos" / "persona_teste.json").read_text("utf-8")
    )


@cache
def _resultado() -> ResultadoPipeline:
    return gerar_plano_verificado(_questionario(), ProvedorSimulado(), progresso=lambda _: None)


@pytest.fixture
def fabrica() -> Iterator[sessionmaker[Session]]:
    motor = criar_motor("sqlite://")
    migrar(motor)
    yield fabrica_sessoes(motor)
    motor.dispose()


def _conta(s: Session, identidade: Identidade) -> int:
    u = r.entrar(s, identidade)
    assert isinstance(u, Utilizador)
    return u.id


def _com_plano(s: Session, identidade: Identidade) -> tuple[int, r.PlanoDaConta]:
    uid = _conta(s, identidade)
    r.guardar_consentimentos(s, uid, "v1")
    qid = r.guardar_questionario(s, uid, _questionario())
    res = _resultado()
    return uid, r.guardar_plano(s, uid, qid, res.plano, res.estrategia, res.modelo)


def test_aceitou_privacidade_so_nesta_versao_e_so_o_proprio(
    fabrica: sessionmaker[Session],
) -> None:
    with fabrica.begin() as s:
        a, _ = _com_plano(s, A)  # aceitou a versão «v1»
        b = _conta(s, B)
        assert r.aceitou_privacidade(s, a, "v1")
        assert not r.aceitou_privacidade(s, a, "v2")  # texto novo: tem de a abrir
        assert not r.aceitou_privacidade(s, b, "v1")  # B nunca aceitou


# ---------------------------------------------------------------- Entrada


def test_primeiro_login_cria_conta_e_o_segundo_reutiliza(fabrica: sessionmaker[Session]) -> None:
    with fabrica.begin() as s:
        primeiro = _conta(s, A)
    with fabrica.begin() as s:
        assert _conta(s, A) == primeiro
        u = s.get(Utilizador, primeiro)
        assert u is not None
        assert (u.sub, u.fornecedor, u.email) == ("auth0|aaa", "auth0", "a@exemplo.pt")
        assert s.scalar(select(func.count()).select_from(Utilizador)) == 1


def test_email_por_verificar_nao_cria_conta(fabrica: sessionmaker[Session]) -> None:
    with fabrica.begin() as s:
        assert r.entrar(s, A.model_copy(update={"email_verificado": False})) is (
            r.Recusa.EMAIL_POR_VERIFICAR
        )
        assert s.scalar(select(func.count()).select_from(Utilizador)) == 0


def test_mesmo_email_com_outro_metodo_nao_junta_contas(fabrica: sessionmaker[Session]) -> None:
    with fabrica.begin() as s:
        _conta(s, A)
    with fabrica.begin() as s:
        google = Identidade(sub="google-oauth2|zzz", email=A.email, email_verificado=True)
        assert r.entrar(s, google) is r.Recusa.EMAIL_NOUTRO_METODO
        assert s.scalar(select(func.count()).select_from(Utilizador)) == 1


def test_email_alterado_no_auth0_e_atualizado(fabrica: sessionmaker[Session]) -> None:
    with fabrica.begin() as s:
        uid = _conta(s, A)
    with fabrica.begin() as s:
        _conta(s, A.model_copy(update={"email": "novo@exemplo.pt"}))
        assert s.get(Utilizador, uid).email == "novo@exemplo.pt"  # type: ignore[union-attr]


# ---------------------------------------------------------------- Questionário e planos


def test_guarda_e_le_o_ultimo_plano(fabrica: sessionmaker[Session]) -> None:
    with fabrica.begin() as s:
        uid, guardado = _com_plano(s, A)
    with fabrica.begin() as s:
        ultimo = r.ultimo_plano(s, uid)
        assert ultimo is not None
        assert ultimo.id == guardado.id
        assert ultimo.plano == _resultado().plano
        assert ultimo.estrategia == _resultado().estrategia
        assert guardado.idade == ultimo.idade == 68  # do questionário (manutenção, OMS)
        assert r.obter_plano(s, uid, guardado.id).idade == 68  # type: ignore[union-attr]
        assert r.ultimo_questionario(s, uid) == _questionario()
        linha = s.get(PlanoGuardado, guardado.id)
        assert linha is not None
        assert (linha.provedor, linha.modelo) == ("simulado", "persona_teste")
        tipos = s.scalars(select(Consentimento.tipo).where(Consentimento.utilizador_id == uid))
        assert sorted(tipos) == sorted(r.TIPOS_CONSENTIMENTO)


def test_lista_planos_do_mais_recente(fabrica: sessionmaker[Session]) -> None:
    with fabrica.begin() as s:
        uid, primeiro = _com_plano(s, A)
        qid = r.guardar_questionario(s, uid, _questionario())
        res = _resultado()
        segundo = r.guardar_plano(s, uid, qid, res.plano, res.estrategia, res.modelo)
        assert [p.id for p in r.listar_planos(s, uid)] == [segundo.id, primeiro.id]


def test_sem_dados_devolve_vazio(fabrica: sessionmaker[Session]) -> None:
    with fabrica.begin() as s:
        uid = _conta(s, A)
        assert r.ultimo_plano(s, uid) is None
        assert r.ultimo_questionario(s, uid) is None
        assert r.listar_planos(s, uid) == []


# ---------------------------------------------------------------- Isolamento A / B


def test_a_nao_le_dados_de_b(fabrica: sessionmaker[Session]) -> None:
    with fabrica.begin() as s:
        uid_a = _conta(s, A)
        _, plano_b = _com_plano(s, B)
    with fabrica.begin() as s:
        assert r.obter_plano(s, uid_a, plano_b.id) is None
        assert r.ultimo_plano(s, uid_a) is None
        assert r.ultimo_questionario(s, uid_a) is None
        assert r.listar_planos(s, uid_a) == []
        exportado = r.exportar_dados(s, uid_a)
        assert exportado["planos"] == [] and exportado["questionarios"] == []
        assert "b@exemplo.pt" not in str(exportado)


def test_a_nao_grava_plano_no_questionario_de_b(fabrica: sessionmaker[Session]) -> None:
    with fabrica.begin() as s:
        uid_a = _conta(s, A)
        uid_b = _conta(s, B)
        qid_b = r.guardar_questionario(s, uid_b, _questionario())
        res = _resultado()
        with pytest.raises(r.PlanoDeOutro):
            r.guardar_plano(s, uid_a, qid_b, res.plano, res.estrategia, res.modelo)


def test_apagar_a_nao_toca_em_b(fabrica: sessionmaker[Session]) -> None:
    with fabrica.begin() as s:
        uid_a, _ = _com_plano(s, A)
        uid_b, plano_b = _com_plano(s, B)
    with fabrica.begin() as s:
        assert r.apagar_utilizador(s, uid_a) == A.sub
    with fabrica.begin() as s:
        for tabela in (Consentimento, QuestionarioGuardado, PlanoGuardado):
            assert not s.scalars(select(tabela).where(tabela.utilizador_id == uid_a)).all()
        assert s.get(Utilizador, uid_a) is None
        assert r.obter_plano(s, uid_b, plano_b.id) is not None
        assert r.ultimo_questionario(s, uid_b) is not None


# ---------------------------------------------------------------- Exportar e apagar


def test_apagar_plano_so_o_proprio_e_mantem_as_respostas(fabrica: sessionmaker[Session]) -> None:
    with fabrica.begin() as s:
        uid_a, plano_a = _com_plano(s, A)
        uid_b, plano_b = _com_plano(s, B)
    with fabrica.begin() as s:
        assert r.apagar_plano(s, uid_a, plano_b.id) is False  # A não apaga o plano de B
        assert r.obter_plano(s, uid_b, plano_b.id) is not None
    with fabrica.begin() as s:
        assert r.apagar_plano(s, uid_a, plano_a.id) is True
        assert r.apagar_plano(s, uid_a, plano_a.id) is False  # já não existe
    with fabrica.begin() as s:
        assert r.listar_planos(s, uid_a) == []
        assert r.ultimo_questionario(s, uid_a) == _questionario()
        assert [p.id for p in r.listar_planos(s, uid_b)] == [plano_b.id]


def test_exportar_traz_tudo_e_e_json(fabrica: sessionmaker[Session]) -> None:
    with fabrica.begin() as s:
        uid, guardado = _com_plano(s, A)
        dados = r.exportar_dados(s, uid)
    json.dumps(dados)  # serializável
    assert dados["conta"]["email"] == A.email
    assert len(dados["consentimentos"]) == 3
    assert dados["questionarios"][0]["respostas"]["idade"] == _questionario().idade
    assert dados["planos"][0]["id"] == guardado.id
    assert dados["planos"][0]["modelo"] == "persona_teste"
    assert "sub" not in dados["conta"]  # identificador técnico, não é dado da pessoa


def test_apagar_conta_apaga_tudo_e_devolve_o_sub(fabrica: sessionmaker[Session]) -> None:
    with fabrica.begin() as s:
        uid, _ = _com_plano(s, A)
    with fabrica.begin() as s:
        assert r.apagar_utilizador(s, uid) == A.sub
    with fabrica.begin() as s:
        for tabela in (Utilizador, Consentimento, QuestionarioGuardado, PlanoGuardado):
            assert s.scalar(select(func.count()).select_from(tabela)) == 0
        assert r.apagar_utilizador(s, uid) is None  # já não existe
        assert r.exportar_dados(s, uid) == {}


def test_cascata_na_base_de_dados(fabrica: sessionmaker[Session]) -> None:
    """Mesmo apagando só a linha do utilizador, o ON DELETE CASCADE leva o resto."""
    with fabrica.begin() as s:
        uid, _ = _com_plano(s, A)
    with fabrica.begin() as s:
        s.execute(Utilizador.__table__.delete().where(Utilizador.id == uid))
    with fabrica.begin() as s:
        assert s.scalar(select(func.count()).select_from(PlanoGuardado)) == 0


# ---------------------------------------------------------------- Acompanhamento

INICIO = date(2026, 1, 5)
HOJE = INICIO + timedelta(days=70)  # semana 11
PESO = ValoresRegisto(peso_kg=90.0)
QUATRO_SEMANAS = r.Preferencias(frequencia=FrequenciaRegisto.A_CADA_4_SEMANAS)


def _recuar(s: Session, plano_id: int) -> None:
    """O plano passa a ter sido criado em INICIO, a meio do dia."""
    linha = s.get(PlanoGuardado, plano_id)
    assert linha is not None
    linha.criado_em = datetime(INICIO.year, INICIO.month, INICIO.day, 12, tzinfo=UTC)
    s.flush()


def _dia(semana: int) -> date:
    return INICIO + timedelta(days=7 * (semana - 1))


def _com_registo(s: Session, identidade: Identidade) -> tuple[int, r.PlanoDaConta]:
    uid, plano = _com_plano(s, identidade)
    _recuar(s, plano.id)
    r.guardar_registo(s, uid, plano.id, _dia(1), PESO, HOJE)
    return uid, plano


def test_registo_fica_na_semana_da_data(fabrica: sessionmaker[Session]) -> None:
    with fabrica.begin() as s:
        uid, plano = _com_plano(s, A)
        _recuar(s, plano.id)
        registo = r.guardar_registo(s, uid, plano.id, _dia(3) + timedelta(days=6), PESO, HOJE)
        assert registo.semana == 3
        assert registo.valores == PESO
        assert r.listar_registos(s, uid, plano.id) == [registo]


def test_registo_sem_datas_futuras_nem_antes_do_plano(fabrica: sessionmaker[Session]) -> None:
    with fabrica.begin() as s:
        uid, plano = _com_plano(s, A)
        _recuar(s, plano.id)
        with pytest.raises(r.DataFutura):
            r.guardar_registo(s, uid, plano.id, HOJE + timedelta(days=1), PESO, HOJE)
        with pytest.raises(r.DataAntesDoPlano):
            r.guardar_registo(s, uid, plano.id, INICIO - timedelta(days=1), PESO, HOJE)
        prazo_10 = _dia(10) + timedelta(days=6)  # último dia da semana 10 (véspera de HOJE)
        assert r.guardar_registo(s, uid, plano.id, prazo_10, PESO, HOJE).semana == 10


def test_r18_cada_periodo_so_a_partir_do_ultimo_dia(fabrica: sessionmaker[Session]) -> None:
    """29/11/2026: num plano acabado de criar não se regista; a semana 1 abre no dia 6."""
    with fabrica.begin() as s:
        uid, plano = _com_plano(s, A)
        _recuar(s, plano.id)
        with pytest.raises(r.PeriodoPorAbrir) as fechado:
            r.guardar_registo(s, uid, plano.id, INICIO, PESO, INICIO)  # dia da criação
        assert (fechado.value.semana, fechado.value.abre) == (1, INICIO + timedelta(days=6))
        with pytest.raises(r.PeriodoPorAbrir):  # véspera do prazo
            r.guardar_registo(
                s, uid, plano.id, _dia(1) + timedelta(days=5), PESO, _dia(1) + timedelta(days=5)
            )
        prazo = _dia(1) + timedelta(days=6)
        assert r.guardar_registo(s, uid, plano.id, prazo, PESO, prazo).semana == 1
        # Registo atrasado: na semana 3, a semana 2 (já terminada) ainda se regista.
        hoje = _dia(3) + timedelta(days=2)
        assert r.guardar_registo(s, uid, plano.id, _dia(2), PESO, hoje).semana == 2
        with pytest.raises(r.PeriodoPorAbrir):  # a semana 3 ainda não abriu
            r.guardar_registo(s, uid, plano.id, hoje, PESO, hoje)


def test_r18_a_cada_4_semanas_abre_no_fim_do_bloco(fabrica: sessionmaker[Session]) -> None:
    with fabrica.begin() as s:
        uid, plano = _com_plano(s, A)
        _recuar(s, plano.id)
        r.guardar_preferencias(s, uid, QUATRO_SEMANAS)
        hoje = _dia(4) + timedelta(days=5)  # véspera do fim do bloco 1–4
        with pytest.raises(r.PeriodoPorAbrir) as fechado:
            r.guardar_registo(s, uid, plano.id, _dia(2), PESO, hoje)
        assert fechado.value.abre == _dia(4) + timedelta(days=6)
        assert (
            r.guardar_registo(s, uid, plano.id, _dia(2), PESO, hoje + timedelta(days=1)).semana == 2
        )


def test_r18_retificar_na_mesma_semana_mesmo_antes_de_abrir(
    fabrica: sessionmaker[Session],
) -> None:
    """Os registos feitos antes da regra (num período por abrir) continuam retificáveis."""
    with fabrica.begin() as s:
        uid, plano = _com_plano(s, A)
        _recuar(s, plano.id)
        s.add(
            RegistoProgresso(
                utilizador_id=uid, plano_id=plano.id, semana=1, data=INICIO, valores={"peso_kg": 90}
            )
        )
        s.flush()
        (antigo,) = r.listar_registos(s, uid, plano.id)
        novo = r.atualizar_registo(s, uid, antigo.id, INICIO, ValoresRegisto(peso_kg=91.0), INICIO)
        assert novo is not None and novo.valores.peso_kg == 91.0


def test_um_registo_por_periodo_semanal_e_a_cada_4(fabrica: sessionmaker[Session]) -> None:
    with fabrica.begin() as s:
        uid, plano = _com_registo(s, A)
        with pytest.raises(r.PeriodoOcupado) as erro:
            r.guardar_registo(s, uid, plano.id, _dia(1) + timedelta(days=2), PESO, HOJE)
        assert erro.value.semana == 1
        r.guardar_registo(s, uid, plano.id, _dia(2), PESO, HOJE)
        r.guardar_preferencias(s, uid, QUATRO_SEMANAS)
        with pytest.raises(r.PeriodoOcupado):
            r.guardar_registo(s, uid, plano.id, _dia(4), PESO, HOJE)  # bloco 1–4 ocupado
        r.guardar_registo(s, uid, plano.id, _dia(5), PESO, HOJE)
        # Mudar a frequência não apaga registos.
        assert [x.semana for x in r.listar_registos(s, uid, plano.id)] == [1, 2, 5]


def test_retificar_um_registo(fabrica: sessionmaker[Session]) -> None:
    with fabrica.begin() as s:
        uid, plano = _com_registo(s, A)
        segundo = r.guardar_registo(s, uid, plano.id, _dia(2), PESO, HOJE)
        novo = ValoresRegisto(peso_kg=89.0, observacoes="corrigido")
        mesma = r.atualizar_registo(s, uid, segundo.id, _dia(2) + timedelta(days=1), novo, HOJE)
        assert mesma is not None
        assert (mesma.semana, mesma.valores) == (2, novo)
        outra = r.atualizar_registo(s, uid, segundo.id, _dia(5), novo, HOJE)
        assert outra is not None
        assert outra.semana == 5
        with pytest.raises(r.PeriodoOcupado):
            r.atualizar_registo(s, uid, segundo.id, _dia(1), novo, HOJE)
        with pytest.raises(r.DataFutura):
            r.atualizar_registo(s, uid, segundo.id, HOJE + timedelta(days=1), novo, HOJE)


def test_retificar_com_dois_registos_no_bloco_depois_de_mudar_a_frequencia(
    fabrica: sessionmaker[Session],
) -> None:
    with fabrica.begin() as s:
        uid, plano = _com_registo(s, A)
        segundo = r.guardar_registo(s, uid, plano.id, _dia(2), PESO, HOJE)
        r.guardar_preferencias(s, uid, QUATRO_SEMANAS)
        novo = ValoresRegisto(peso_kg=88.0)
        assert r.atualizar_registo(s, uid, segundo.id, _dia(2), novo, HOJE) is not None


def test_apagar_um_registo_liberta_o_periodo(fabrica: sessionmaker[Session]) -> None:
    with fabrica.begin() as s:
        uid, plano = _com_registo(s, A)
        registo = r.listar_registos(s, uid, plano.id)[0]
        assert r.apagar_registo(s, uid, registo.id) is True
        assert r.apagar_registo(s, uid, registo.id) is False
        assert r.listar_registos(s, uid, plano.id) == []
        r.guardar_registo(s, uid, plano.id, _dia(1), PESO, HOJE)


def test_a_nao_le_altera_nem_apaga_registos_de_b(fabrica: sessionmaker[Session]) -> None:
    with fabrica.begin() as s:
        uid_a = _conta(s, A)
        uid_b, plano_b = _com_registo(s, B)
        registo_b = r.listar_registos(s, uid_b, plano_b.id)[0]
    with fabrica.begin() as s:
        assert r.listar_registos(s, uid_a, plano_b.id) == []
        assert r.atualizar_registo(s, uid_a, registo_b.id, _dia(1), PESO, HOJE) is None
        assert r.apagar_registo(s, uid_a, registo_b.id) is False
        assert r.exportar_dados(s, uid_a)["registos_progresso"] == []
        with pytest.raises(r.PlanoDeOutro):
            r.guardar_registo(s, uid_a, plano_b.id, _dia(2), PESO, HOJE)
        assert r.apagar_plano(s, uid_a, plano_b.id) is False
    with fabrica.begin() as s:
        assert r.listar_registos(s, uid_b, plano_b.id) == [registo_b]


def test_exportar_inclui_os_registos(fabrica: sessionmaker[Session]) -> None:
    with fabrica.begin() as s:
        uid, plano = _com_plano(s, A)
        _recuar(s, plano.id)
        valores = ValoresRegisto(peso_kg=90.0, energia=7, observacoes="correu bem")
        r.guardar_registo(s, uid, plano.id, _dia(2), valores, HOJE)
        dados = r.exportar_dados(s, uid)
    json.dumps(dados)
    exportado = dados["registos_progresso"][0]
    assert (exportado["plano_id"], exportado["semana"]) == (plano.id, 2)
    assert exportado["data"] == _dia(2).isoformat()
    assert exportado["valores"] == {"peso_kg": 90.0, "energia": 7, "observacoes": "correu bem"}
    assert exportado["criado_em"] and exportado["alterado_em"]


def test_apagar_a_conta_apaga_os_registos(fabrica: sessionmaker[Session]) -> None:
    with fabrica.begin() as s:
        uid_a, _ = _com_registo(s, A)
        uid_b, plano_b = _com_registo(s, B)
    with fabrica.begin() as s:
        r.apagar_utilizador(s, uid_a)
    with fabrica.begin() as s:
        linhas = s.scalars(select(RegistoProgresso)).all()
        assert [x.utilizador_id for x in linhas] == [uid_b]
        assert r.listar_registos(s, uid_b, plano_b.id)


def test_cascata_leva_os_registos(fabrica: sessionmaker[Session]) -> None:
    with fabrica.begin() as s:
        uid, _ = _com_registo(s, A)
    with fabrica.begin() as s:
        s.execute(Utilizador.__table__.delete().where(Utilizador.id == uid))
    with fabrica.begin() as s:
        assert s.scalar(select(func.count()).select_from(RegistoProgresso)) == 0


def test_apagar_um_plano_apaga_os_registos_dele(fabrica: sessionmaker[Session]) -> None:
    with fabrica.begin() as s:
        uid, plano = _com_registo(s, A)
        qid = r.guardar_questionario(s, uid, _questionario())
        res = _resultado()
        outro = r.guardar_plano(s, uid, qid, res.plano, res.estrategia, res.modelo)
        _recuar(s, outro.id)
        r.guardar_registo(s, uid, outro.id, _dia(1), PESO, HOJE)
    with fabrica.begin() as s:
        assert r.apagar_plano(s, uid, plano.id)
        assert r.listar_registos(s, uid, plano.id) == []
        assert len(r.listar_registos(s, uid, outro.id)) == 1


def _outro_plano(s: Session, uid: int) -> r.PlanoDaConta:
    qid = r.guardar_questionario(s, uid, _questionario())
    res = _resultado()
    outro = r.guardar_plano(s, uid, qid, res.plano, res.estrategia, res.modelo)
    _recuar(s, outro.id)
    return outro


def test_so_o_plano_atual_aceita_registos(fabrica: sessionmaker[Session]) -> None:
    """29/11/2026: um só plano ativo; os anteriores ficam só para consulta."""
    with fabrica.begin() as s:
        uid, antigo = _com_registo(s, A)
        (registo,) = r.listar_registos(s, uid, antigo.id)
        novo = _outro_plano(s, uid)
        assert r.plano_atual_id(s, uid) == novo.id
    with fabrica.begin() as s:
        with pytest.raises(r.PlanoAnterior):
            r.guardar_registo(s, uid, antigo.id, _dia(3), PESO, HOJE)
        with pytest.raises(r.PlanoAnterior):
            r.atualizar_registo(s, uid, registo.id, _dia(1), ValoresRegisto(peso_kg=91.0), HOJE)
        assert not r.apagar_registo(s, uid, registo.id)
        assert r.listar_registos(s, uid, antigo.id) == [registo]  # o histórico fica igual
        assert r.guardar_registo(s, uid, novo.id, _dia(1), PESO, HOJE).semana == 1


def test_apagar_o_plano_atual_torna_atual_o_anterior(fabrica: sessionmaker[Session]) -> None:
    with fabrica.begin() as s:
        uid, antigo = _com_registo(s, A)
        novo = _outro_plano(s, uid)
    with fabrica.begin() as s:
        assert r.apagar_plano(s, uid, novo.id)
        assert r.plano_atual_id(s, uid) == antigo.id
        assert r.guardar_registo(s, uid, antigo.id, _dia(3), PESO, HOJE).semana == 3
        assert r.apagar_plano(s, uid, antigo.id)
        assert r.plano_atual_id(s, uid) is None


def test_plano_atual_de_a_nao_depende_de_b(fabrica: sessionmaker[Session]) -> None:
    with fabrica.begin() as s:
        uid_a, plano_a = _com_plano(s, A)
        uid_b, plano_b = _com_plano(s, B)  # mais recente, mas de outra conta
        _recuar(s, plano_a.id)
        assert r.plano_atual_id(s, uid_a) == plano_a.id
        assert r.plano_atual_id(s, uid_b) == plano_b.id
        assert r.guardar_registo(s, uid_a, plano_a.id, _dia(1), PESO, HOJE).semana == 1
        _outro_plano(s, uid_b)  # o plano novo de B não torna anterior o de A
        assert r.guardar_registo(s, uid_a, plano_a.id, _dia(2), PESO, HOJE).semana == 2


def test_os_lembretes_seguem_o_plano_atual(fabrica: sessionmaker[Session]) -> None:
    with fabrica.begin() as s:
        uid, antigo = _com_plano(s, A)
        novo = _outro_plano(s, uid)
        (d,) = r.destinatarios_de_lembretes(s)
        assert d.plano_id == novo.id == r.plano_atual_id(s, uid) != antigo.id


def test_o_plano_novo_traz_as_preferencias_do_questionario(fabrica: sessionmaker[Session]) -> None:
    with fabrica.begin() as s:
        uid = _conta(s, A)
        assert r.obter_preferencias(s, uid) == r.Preferencias()
        q = _questionario().model_copy(
            update={
                "acompanhamento_ativo": False,
                "frequencia_registo": FrequenciaRegisto.A_CADA_4_SEMANAS,
            }
        )
        qid = r.guardar_questionario(s, uid, q)
        res = _resultado()
        guardado = r.guardar_plano(s, uid, qid, res.plano, res.estrategia, res.modelo)
        assert guardado.peso_kg == q.peso_kg
        assert r.obter_preferencias(s, uid) == r.Preferencias(
            ativo=False, frequencia=FrequenciaRegisto.A_CADA_4_SEMANAS
        )
        r.guardar_preferencias(s, uid, r.Preferencias())  # alterável na conta
        assert r.obter_preferencias(s, uid) == r.Preferencias()


# ---------------------------------------------------------------- Migrações


def test_migracao_0002_copia_as_preferencias_das_ultimas_respostas(tmp_path: Path) -> None:
    motor = criar_motor(f"sqlite:///{tmp_path / 'm.db'}")
    config = Config()
    config.set_main_option("script_location", str(files("vigoria.dados") / "migracoes"))
    primeira = json.dumps({"acompanhamento_ativo": True, "frequencia_registo": "semanal"})
    ultima = json.dumps({"acompanhamento_ativo": False, "frequencia_registo": "a_cada_4_semanas"})
    with motor.begin() as ligacao:
        config.attributes["connection"] = ligacao
        command.upgrade(config, "0001")
        for uid in (1, 2):
            ligacao.execute(
                text(
                    "INSERT INTO utilizador (id, sub, fornecedor, email, criado_em) "
                    "VALUES (:id, :sub, 'auth0', :email, '2026-01-01')"
                ),
                {"id": uid, "sub": f"auth0|{uid}", "email": f"{uid}@exemplo.pt"},
            )
        for qid, respostas in ((1, primeira), (2, ultima)):
            ligacao.execute(
                text(
                    "INSERT INTO questionario (id, utilizador_id, respostas, criado_em) "
                    "VALUES (:id, 1, :respostas, '2026-01-01')"
                ),
                {"id": qid, "respostas": respostas},
            )
    migrar(motor)
    with fabrica_sessoes(motor).begin() as s:
        assert r.obter_preferencias(s, 1) == r.Preferencias(
            ativo=False, frequencia=FrequenciaRegisto.A_CADA_4_SEMANAS
        )
        assert r.obter_preferencias(s, 2) == r.Preferencias()  # sem respostas: por omissão
        # No SQLite, recriar a tabela «utilizador» apagaria tudo o que dela depende (cascata).
        assert s.scalar(select(func.count()).select_from(QuestionarioGuardado)) == 2
        assert s.scalar(select(func.count()).select_from(Utilizador)) == 2
    motor.dispose()


def test_migracao_0002_para_tras_nao_apaga_as_contas(tmp_path: Path) -> None:
    motor = criar_motor(f"sqlite:///{tmp_path / 'm.db'}")
    migrar(motor)
    with fabrica_sessoes(motor).begin() as s:
        uid, plano = _com_registo(s, A)
    config = Config()
    config.set_main_option("script_location", str(files("vigoria.dados") / "migracoes"))
    with motor.begin() as ligacao:
        config.attributes["connection"] = ligacao
        command.downgrade(config, "0001")
    with motor.connect() as ligacao:
        assert ligacao.scalar(text("SELECT count(*) FROM questionario")) == 1
        assert ligacao.scalar(text("SELECT count(*) FROM plano")) == 1
        assert ligacao.scalar(text("SELECT count(*) FROM registo_progresso")) == 0
    migrar(motor)  # e volta a subir, sem perder nada
    with fabrica_sessoes(motor).begin() as s:
        assert r.obter_plano(s, uid, plano.id) is not None
    motor.dispose()


def test_migracoes_criam_o_esquema_das_tabelas(tmp_path: Path) -> None:
    motor = criar_motor(f"sqlite:///{tmp_path / 'm.db'}")
    migrar(motor)
    migrar(motor)  # repetir não faz nada
    insp = inspect(motor)
    assert set(insp.get_table_names()) - {"alembic_version"} == set(Base.metadata.tables)
    for nome, tabela in Base.metadata.tables.items():
        assert {c["name"] for c in insp.get_columns(nome)} == {c.name for c in tabela.columns}
    motor.dispose()


def test_postgresql_com_limite_de_tempo_e_ligacoes_verificadas(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Sem limite, uma página fica a rodar enquanto o Neon acorda (ou se não responder)."""
    from vigoria.dados import bd

    opcoes: dict[str, object] = {}

    def espiao(_url: str, **o: object) -> object:
        opcoes.update(o)
        return create_engine("sqlite://")

    monkeypatch.setattr(bd, "create_engine", espiao)
    bd.criar_motor("postgresql+psycopg://u:p@exemplo.invalid/bd")
    assert opcoes["connect_args"] == {"connect_timeout": bd.TIMEOUT_LIGACAO_S}
    assert opcoes["pool_pre_ping"] is True
    assert opcoes["pool_recycle"] == bd.POOL_RECYCLE_S == 240


# ---------------------------------------------------------------- Lembretes (Fase 8)

SEGREDO = SecretStr("s" * 48)
AGORA = datetime(2026, 11, 7, 9, 7, tzinfo=UTC)
SEMANA_1 = Lembrete(semanas=(1, 1), numero=1)


def test_o_plano_novo_traz_a_escolha_dos_lembretes(fabrica: sessionmaker[Session]) -> None:
    with fabrica.begin() as s:
        uid = _conta(s, A)
        qid = r.guardar_questionario(
            s, uid, _questionario().model_copy(update={"lembretes_email": False})
        )
        res = _resultado()
        r.guardar_plano(s, uid, qid, res.plano, res.estrategia, res.modelo)
        assert r.obter_preferencias(s, uid).lembretes_email is False
        r.guardar_preferencias(s, uid, r.Preferencias(lembretes_email=True))
        assert r.obter_preferencias(s, uid).lembretes_email is True


def test_destinatarios_so_com_acompanhamento_e_lembretes(fabrica: sessionmaker[Session]) -> None:
    with fabrica.begin() as s:
        a, plano_a = _com_plano(s, A)
        b, _ = _com_plano(s, B)
        r.guardar_preferencias(s, b, r.Preferencias(lembretes_email=False))
        (d,) = r.destinatarios_de_lembretes(s)
        assert (d.utilizador_id, d.plano_id, d.email, d.sub) == (a, plano_a.id, A.email, A.sub)
        r.guardar_preferencias(s, a, r.Preferencias(ativo=False))
        assert r.destinatarios_de_lembretes(s) == []


def test_registar_lembrete_nao_repete_nem_aceita_planos_de_outro(
    fabrica: sessionmaker[Session],
) -> None:
    with fabrica.begin() as s:
        a, plano_a = _com_plano(s, A)
        b, _ = _com_plano(s, B)
        with pytest.raises(r.PlanoDeOutro):
            r.registar_lembrete(s, b, plano_a.id, SEMANA_1, AGORA)
        r.registar_lembrete(s, a, plano_a.id, SEMANA_1, AGORA)
        (feito,) = r.lembretes_enviados(s, a, plano_a.id)
        assert (feito.semanas, feito.numero, feito.dia) == ((1, 1), 1, date(2026, 11, 7))
        assert r.lembretes_enviados(s, b, plano_a.id) == []
    with pytest.raises(IntegrityError), fabrica.begin() as s:
        r.registar_lembrete(s, a, plano_a.id, SEMANA_1, AGORA)


def test_cancelar_lembretes_pela_ligacao(fabrica: sessionmaker[Session]) -> None:
    with fabrica.begin() as s:
        a = _conta(s, A)
        b = _conta(s, B)
    agora = datetime(2026, 11, 12, 9, 7, tzinfo=UTC)
    token_a = gerar_token(a, A.sub, SEGREDO, agora)
    invalido = EstadoToken.INVALIDO
    with fabrica.begin() as s:
        assert cancelar_lembretes(s, token_a, None, agora) is invalido  # sem segredo
        assert cancelar_lembretes(s, gerar_token(b, A.sub, SEGREDO, agora), SEGREDO, agora) is (
            invalido
        )
        _, expira, assinatura = token_a.split(".")
        assert cancelar_lembretes(s, f"999.{expira}.{assinatura}", SEGREDO, agora) is invalido
        depois = agora + timedelta(days=91)
        assert cancelar_lembretes(s, token_a, SEGREDO, depois) is EstadoToken.EXPIRADO
        assert r.obter_preferencias(s, a).lembretes_email is True
        assert cancelar_lembretes(s, token_a, SEGREDO, agora) is EstadoToken.VALIDO
    with fabrica.begin() as s:
        assert r.obter_preferencias(s, a) == r.Preferencias(lembretes_email=False)
        assert r.obter_preferencias(s, b).lembretes_email is True  # B não muda
    # Conta na Gestão uma só vez: um segundo clique (já desligados) não soma (26/11/2026).
    with fabrica.begin() as s:
        assert cancelar_lembretes(s, token_a, SEGREDO, agora) is EstadoToken.VALIDO
        numeros = gestao.resumo(s, agora.date()).contagens
        assert numeros[gestao.TipoContagem.LEMBRETES_CANCELADOS].total == 1


def test_lembretes_na_exportacao_e_apagados_com_a_conta_e_o_plano(
    fabrica: sessionmaker[Session],
) -> None:
    with fabrica.begin() as s:
        a, plano_a = _com_plano(s, A)
        b, plano_b = _com_plano(s, B)
        r.registar_lembrete(s, a, plano_a.id, SEMANA_1, AGORA)
        r.registar_lembrete(s, b, plano_b.id, SEMANA_1, AGORA)
        dados = json.loads(json.dumps(r.exportar_dados(s, a)))
        assert dados["lembretes_enviados"] == [
            {
                "plano_id": plano_a.id,
                "semanas": [1, 1],
                "numero": 1,
                "enviado_em": dados["lembretes_enviados"][0]["enviado_em"],
            }
        ]
        assert dados["conta"]["lembretes_email"] is True
    with fabrica.begin() as s:
        r.apagar_utilizador(s, a)
        assert s.scalar(select(func.count()).select_from(LembreteEnviado)) == 1
        assert r.apagar_plano(s, b, plano_b.id)
        assert s.scalar(select(func.count()).select_from(LembreteEnviado)) == 0


def test_migracao_0003_copia_a_escolha_dos_lembretes(tmp_path: Path) -> None:
    motor = criar_motor(f"sqlite:///{tmp_path / 'm.db'}")
    config = Config()
    config.set_main_option("script_location", str(files("vigoria.dados") / "migracoes"))
    with motor.begin() as ligacao:
        config.attributes["connection"] = ligacao
        command.upgrade(config, "0002")
        for uid in (1, 2):
            ligacao.execute(
                text(
                    "INSERT INTO utilizador (id, sub, fornecedor, email, criado_em) "
                    "VALUES (:id, :sub, 'auth0', :email, '2026-01-01')"
                ),
                {"id": uid, "sub": f"auth0|{uid}", "email": f"{uid}@exemplo.pt"},
            )
        for qid, lembretes in ((1, True), (2, False)):
            ligacao.execute(
                text(
                    "INSERT INTO questionario (id, utilizador_id, respostas, criado_em) "
                    "VALUES (:id, 1, :respostas, '2026-01-01')"
                ),
                {"id": qid, "respostas": json.dumps({"lembretes_email": lembretes})},
            )
    migrar(motor)
    with fabrica_sessoes(motor).begin() as s:
        assert r.obter_preferencias(s, 1).lembretes_email is False  # as últimas respostas
        assert r.obter_preferencias(s, 2).lembretes_email is True  # sem respostas
        assert s.scalar(select(func.count()).select_from(QuestionarioGuardado)) == 2
    with motor.begin() as ligacao:  # e para trás, sem apagar as contas
        config.attributes["connection"] = ligacao
        command.downgrade(config, "0002")
        assert ligacao.scalar(text("SELECT count(*) FROM questionario")) == 2
        assert ligacao.scalar(text("SELECT count(*) FROM utilizador")) == 2
    motor.dispose()
