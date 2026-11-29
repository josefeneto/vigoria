"""Ginásio ou piscina (REGRAS_DOMINIO §5.3, G1 a G5): modelo, regras, estratégia, semana-tipo,
passo 3 do questionário e o que segue para a LLM."""

import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from vigoria.conteudo.carregar import carregar_avisos
from vigoria.interface.passos import (
    limpar_condicionais,
    montar_questionario,
    respostas_de_questionario,
    validar_passo,
)
from vigoria.modelos.plano import DiaSemana
from vigoria.modelos.questionario import Questionario
from vigoria.motor.estrategia import gerar_estrategia
from vigoria.motor.gerador import dados_questionario
from vigoria.motor.semana import TIPOS_FORCA, construir_semana, sessoes
from vigoria.regras import ginasio, textos

RAIZ = Path(__file__).resolve().parents[1]
D = DiaSemana


def _dados(**alteracoes: Any) -> dict[str, Any]:
    dados = json.loads((RAIZ / "exemplos" / "persona_teste.json").read_text("utf-8"))
    dados.pop("dias_semana", None)
    return dados | {"dias_treino": ["segunda", "quarta", "sexta"]} | alteracoes


def _q(**alteracoes: Any) -> Questionario:
    return Questionario.model_validate(_dados(**alteracoes))


def _com_ginasio(atividades: list[str], dias: list[str], minutos: int, **mais: Any) -> Questionario:
    return _q(
        ginasio=True,
        ginasio_atividades=atividades,
        ginasio_dias=dias,
        ginasio_minutos=minutos,
        **mais,
    )


SEG_A_SEX = ["segunda", "terca", "quarta", "quinta", "sexta"]


# ---------------------------------------------------------------- Modelo


def test_questionario_antigo_sem_ginasio_continua_valido() -> None:
    dados = _dados()
    dados.pop("ginasio")
    q = Questionario.model_validate(dados)
    assert q.ginasio is None and not ginasio.frequenta(q)
    assert ginasio.minutos_aerobios_semana(q) == 0


def test_com_ginasio_pede_atividades_dias_e_minutos() -> None:
    for falta in ("ginasio_atividades", "ginasio_dias", "ginasio_minutos"):
        dados = _dados(
            ginasio=True, ginasio_atividades=["cardio"], ginasio_dias=["terca"], ginasio_minutos=45
        )
        dados.pop(falta)
        with pytest.raises(ValidationError, match=falta):
            Questionario.model_validate(dados)


def test_sem_ginasio_nao_aceita_os_outros_campos() -> None:
    with pytest.raises(ValidationError, match="ginasio_dias"):
        _q(ginasio=False, ginasio_dias=["terca"])


def test_minutos_so_das_opcoes() -> None:
    with pytest.raises(ValidationError):
        _com_ginasio(["cardio"], ["terca"], 50)


def test_dias_de_ginasio_ordenados_sem_repeticoes() -> None:
    q = _com_ginasio(["cardio"], ["sexta", "terca", "sexta"], 30)
    assert q.ginasio_dias == [D.TERCA, D.SEXTA]


# ---------------------------------------------------------------- G1 e G2


@pytest.mark.parametrize(
    ("atividades", "esperado"),
    [
        (["cardio"], 135),
        (["aulas"], 135),
        (["hidroginastica"], 135),
        (["natacao"], 135),
        (["musculacao", "cardio"], 135),  # a sessão inteira conta
        (["musculacao"], 0),
        (["outra"], 0),
        (["musculacao", "outra"], 0),
    ],
)
def test_g1_minutos_aerobios(atividades: list[str], esperado: int) -> None:
    q = _com_ginasio(atividades, ["terca", "quinta", "sabado"], 45)
    assert ginasio.minutos_aerobios_semana(q) == esperado


@pytest.mark.parametrize(
    ("dias", "minutos", "suficiente"),
    [
        (["terca", "quinta", "sabado"], 45, False),  # 135
        (["terca", "quinta"], 60, False),  # 120
        (SEG_A_SEX, 30, True),  # 150: exatamente no limiar
        (["terca", "quinta"], 90, True),  # 180
        (["sabado"], 90, False),
    ],
)
def test_g2_limiar_de_150_minutos(dias: list[str], minutos: int, suficiente: bool) -> None:
    assert ginasio.aerobia_suficiente(_com_ginasio(["natacao"], dias, minutos)) is suficiente


def _avisos_disponibilidade(e_avisos: tuple[str, ...]) -> set[str]:
    todos = {
        textos.DISPONIBILIDADE_1_DIA,
        textos.DISPONIBILIDADE_2_DIAS,
        textos.DISPONIBILIDADE_1_DIA_GINASIO,
    }
    return todos & set(e_avisos)


def test_g2_um_dia_em_casa_com_aerobia_suficiente() -> None:
    q = _com_ginasio(["cardio"], ["terca", "quinta"], 90, dias_treino=["sabado"])
    e = gerar_estrategia(q)
    assert not e.caminhada_diaria_extra
    assert _avisos_disponibilidade(e.avisos) == {textos.DISPONIBILIDADE_1_DIA_GINASIO}
    livres = [s for s in construir_semana(e, q) if s.duracao_min == 0]
    rotulo = carregar_avisos().rotulos.semana["caminhada_leve"].atividade
    assert livres and all(s.atividade == rotulo for s in livres)


def test_g2_dois_dias_em_casa_com_aerobia_suficiente_sem_aviso() -> None:
    q = _com_ginasio(["aulas"], ["terca", "quinta"], 90, dias_treino=["segunda", "sexta"])
    e = gerar_estrategia(q)
    assert not e.caminhada_diaria_extra
    assert _avisos_disponibilidade(e.avisos) == set()


@pytest.mark.parametrize("dias_casa", [["sabado"], ["segunda", "sexta"]])
def test_g2_sem_aerobia_suficiente_fica_como_antes(dias_casa: list[str]) -> None:
    q = _com_ginasio(["musculacao"], ["terca", "quinta"], 90, dias_treino=dias_casa)
    e = gerar_estrategia(q)
    assert e.caminhada_diaria_extra
    esperado = (
        textos.DISPONIBILIDADE_1_DIA if len(dias_casa) == 1 else textos.DISPONIBILIDADE_2_DIAS
    )
    assert _avisos_disponibilidade(e.avisos) == {esperado}


def test_g2_tres_dias_em_casa_nao_muda_nada() -> None:
    e = gerar_estrategia(_com_ginasio(["cardio"], ["terca"], 30))
    assert not e.caminhada_diaria_extra and _avisos_disponibilidade(e.avisos) == set()


# ---------------------------------------------------------------- G3


def _forca(q: Questionario) -> set[DiaSemana]:
    return {d for d, tipo in sessoes(q).items() if tipo in TIPOS_FORCA}


def test_g3_forca_em_casa_sai_do_dia_de_musculacao() -> None:
    q = _q()  # casa: seg, qua, sex; 2 dias de força, um deles à segunda
    assert D.SEGUNDA in _forca(q) and len(_forca(q)) == 2
    com = _com_ginasio(["musculacao"], ["segunda"], 60)
    assert _forca(com) == {D.QUARTA, D.SEXTA}
    assert sessoes(com)[D.SEGUNDA] not in TIPOS_FORCA


def test_g3_sem_musculacao_nao_muda_a_semana() -> None:
    assert sessoes(_com_ginasio(["cardio", "aulas"], ["segunda"], 60)) == sessoes(_q())


def test_g3_todos_os_dias_de_casa_com_musculacao_ficam_sem_forca() -> None:
    q = _com_ginasio(["musculacao"], ["segunda", "quarta", "sexta"], 60)
    assert _forca(q) == set()
    assert set(sessoes(q)) == {D.SEGUNDA, D.QUARTA, D.SEXTA}


def test_g3_nunca_forca_seguida_nem_em_dia_de_musculacao() -> None:
    from itertools import combinations

    dias = [d.value for d in D]
    for n_casa in range(1, 8):
        for casa in combinations(dias, n_casa):
            for musc in (["segunda"], ["terca", "sabado"], ["quarta", "quinta", "domingo"]):
                q = _com_ginasio(["musculacao"], musc, 45, dias_treino=list(casa))
                forca = _forca(q)
                assert not forca & {D(m) for m in musc}
                ordem = list(D)
                indices = sorted(ordem.index(d) for d in forca)
                if len(indices) > 1:
                    pares = zip(indices, indices[1:] + indices[:1], strict=True)
                    assert all((b - a) % 7 > 1 for a, b in pares)


# ---------------------------------------------------------------- G4 e G5


def test_g4_sem_dia_livre_pede_descanso() -> None:
    q = _com_ginasio(["natacao"], ["terca", "quinta", "sabado", "domingo"], 45)
    assert textos.GINASIO_DESCANSO in gerar_estrategia(q).avisos


def test_g4_com_um_dia_livre_sem_nota() -> None:
    q = _com_ginasio(["natacao"], ["terca", "quinta", "sabado"], 45)
    assert textos.GINASIO_DESCANSO not in gerar_estrategia(q).avisos
    assert textos.GINASIO_DESCANSO not in gerar_estrategia(_q(ginasio=False)).avisos


@pytest.mark.parametrize(
    ("atividade", "dias", "aviso"),
    [
        ("sedentario", ["terca", "quinta", "sabado"], True),
        ("sedentario", ["terca", "quinta"], False),
        ("ligeiro", ["terca", "quinta", "sabado"], False),
    ],
)
def test_g5_sedentario_com_ginasio(atividade: str, dias: list[str], aviso: bool) -> None:
    q = _com_ginasio(["cardio"], dias, 45, atividade_atual=atividade)
    texto = textos.GINASIO_SEDENTARIO.format(dias=len(dias))
    assert (texto in gerar_estrategia(q).avisos) is aviso
    assert "{dias}" not in textos.GINASIO_SEDENTARIO.format(dias=3)


def test_ginasio_nao_alivia_a_seguranca() -> None:
    """Intensidade, modo e restrições iguais com e sem ginásio."""
    sem = gerar_estrategia(_q(ginasio=False))
    com = gerar_estrategia(_com_ginasio(["musculacao", "cardio"], SEG_A_SEX, 90))
    assert com.intensidade_efetiva == sem.intensidade_efetiva
    assert com.modo == sem.modo and com.restricoes == sem.restricoes


# ---------------------------------------------------------------- Passo 3 e LLM


def _r(**alteracoes: Any) -> dict[str, Any]:
    return respostas_de_questionario(_q()) | alteracoes


def _codigos(respostas: dict[str, Any]) -> list[tuple[str, str]]:
    return [(e.campo, e.codigo.value) for e in validar_passo("3", respostas)]


def test_passo_3_pergunta_sempre_o_ginasio() -> None:
    assert _codigos(_r(ginasio=None)) == [("ginasio", "obrigatorio")]
    assert _codigos(_r(ginasio=False)) == []


def test_passo_3_com_ginasio_pede_o_resto() -> None:
    assert _codigos(_r(ginasio=True)) == [
        ("ginasio_atividades", "obrigatorio"),
        ("ginasio_dias", "obrigatorio"),
        ("ginasio_minutos", "obrigatorio"),
    ]
    completo = _r(
        ginasio=True, ginasio_atividades=["cardio"], ginasio_dias=["terca"], ginasio_minutos=60
    )
    assert _codigos(completo) == []
    assert montar_questionario(completo).ginasio_minutos == 60


def test_responder_nao_apaga_as_outras_respostas_do_ginasio() -> None:
    respostas = _r(
        ginasio=False, ginasio_atividades=["cardio"], ginasio_dias=["terca"], ginasio_minutos=60
    )
    limpas = limpar_condicionais(respostas)
    assert not {"ginasio_atividades", "ginasio_dias", "ginasio_minutos"} & set(limpas)
    q = montar_questionario(respostas)
    assert q.ginasio is False and q.ginasio_dias == []


def test_volta_igual_ao_reabrir() -> None:
    q = _com_ginasio(["aulas", "natacao"], ["terca", "sabado"], 45)
    assert montar_questionario(respostas_de_questionario(q)) == q


def test_llm_recebe_so_se_frequenta_e_o_que_faz() -> None:
    com = dados_questionario(_com_ginasio(["natacao"], ["terca"], 45))
    assert com["ginasio"] is True and com["ginasio_atividades"] == ["natacao"]
    assert "ginasio_dias" not in com and "ginasio_minutos" not in com
    sem = dados_questionario(_q(ginasio=False))
    assert sem["ginasio"] is False and "ginasio_atividades" not in sem
