"""Ginásio ou piscina (REGRAS_DOMINIO §5.3, G1 a G5; decisão do José de 29/11/2026).

Funções puras, sem I/O. O ginásio nunca alivia uma regra de segurança: a intensidade, o modo
prudente e as restrições não dependem destas funções.
"""

from collections.abc import Iterable

from vigoria.modelos.questionario import AtividadeAtual, AtividadeGinasio, DiaSemana, Questionario

A = AtividadeGinasio

# G1: contam como atividade aeróbia; a musculação e «outra» não.
AEROBIAS = frozenset({A.CARDIO, A.AULAS, A.HIDROGINASTICA, A.NATACAO})
# G2: a partir destes minutos aeróbios por semana, a caminhada diária passa a opcional.
MINUTOS_AEROBIOS_SUFICIENTES = 150
# G5: «sedentário» com tantos dias de ginásio ou mais é incoerente (aviso, sem bloquear).
DIAS_INCOERENTE_SEDENTARIO = 3


def frequenta(q: Questionario) -> bool:
    """Respondeu que frequenta ginásio ou piscina (os questionários antigos não dizem)."""
    return q.ginasio is True


def minutos_aerobios_semana(q: Questionario) -> int:
    """G1: dias × duração média, se fizer pelo menos uma atividade aeróbia; senão 0."""
    if not frequenta(q) or not AEROBIAS.intersection(q.ginasio_atividades):
        return 0
    return len(q.ginasio_dias) * (q.ginasio_minutos or 0)


def aerobia_suficiente(q: Questionario) -> bool:
    """G2: o ginásio ou a piscina já dão a atividade aeróbia recomendada."""
    return minutos_aerobios_semana(q) >= MINUTOS_AEROBIOS_SUFICIENTES


def dias_musculacao(q: Questionario) -> frozenset[DiaSemana]:
    """G3: dias em que faz musculação no ginásio (em casa, sem força nesses dias)."""
    if not frequenta(q) or A.MUSCULACAO not in q.ginasio_atividades:
        return frozenset()
    return frozenset(q.ginasio_dias)


def sem_dia_livre(q: Questionario, dias_casa: Iterable[DiaSemana]) -> bool:
    """G4: entre casa e ginásio, todos os dias da semana têm treino."""
    ginasio = set(q.ginasio_dias) if frequenta(q) else set()
    return set(dias_casa) | ginasio >= set(DiaSemana)


def sedentario_incoerente(q: Questionario) -> bool:
    """G5: «sedentário» e ginásio ou piscina em 3 dias por semana ou mais."""
    return (
        q.atividade_atual is AtividadeAtual.SEDENTARIO
        and frequenta(q)
        and len(q.ginasio_dias) >= DIAS_INCOERENTE_SEDENTARIO
    )
