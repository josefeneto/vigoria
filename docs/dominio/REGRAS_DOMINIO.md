# Regras de domínio da Vigoria

> Fonte única dos valores, limiares e decisões que o motor aplica. Derivado do Prompt Universal v2 e dos volumes 1 a 3 do Projeto Vitalidade Sénior, com as decisões do José de 25/10/2026.
> Tudo o que aqui está é calculado em `src/vigoria/regras/` — **nunca** pela LLM.
> Quando este documento e os volumes de referência divergirem, prevalece este documento. O Volume 2 já foi revisto para coincidir com a secção 6.
> As decisões estão tomadas, mas os valores ainda não foram revistos por um profissional de saúde. Essa revisão é condição para o lançamento público.

---

## 1. Âmbito e elegibilidade

| Situação | Decisão do motor |
|---|---|
| Idade < 18 | Não gera plano. Mensagem: «A Vigoria destina-se a maiores de 18 anos.» |
| Gravidez declarada (4.C) | Não gera plano. Mensagem: «A Vigoria não é recomendável para situações de gravidez.» Acrescenta uma frase cordial a sugerir que fale com o seu médico ou obstetra sobre atividade física nesta fase. |
| IMC < 35 e nenhuma situação desta tabela que leve a modo prudente | Versão-base. Todas as intensidades disponíveis. |
| IMC ≥ 35 kg/m² | **Modo prudente**: intensidade efetiva máxima «Ligeira», sem exercícios de impacto, aviso destacado de orientação individualizada antes de iniciar. (Critério editorial do Vol. 1: cerca de 40 % acima de 24,9; não é um limite médico universal.) |
| Qualquer situação marcada «prudente» na tabela 1.1 | **Modo prudente**: intensidade efetiva máxima «Média», sem intervalos nem exercícios de impacto, aviso destacado de orientação individualizada antes de iniciar (Vol. 1). |
| Medicação que altera a resposta cardíaca: resposta «sim» **ou «não sei»** | Intensidade por escala de esforço percebido e teste da fala; o plano **não** usa a frequência cardíaca como referência. |

Se se aplicarem várias linhas, vale a mais restritiva.

### 1.1 Condições e limitações do questionário

Cada opção do questionário (passo 2) tem uma consequência definida. Nenhuma opção fica sem regra.

| Opção no questionário | Modo | Consequências adicionais |
|---|---|---|
| Hipertensão controlada | base | Qualquer intensificação (intervalos, ritmo vigoroso) com nota de validação médica prévia |
| Hipertensão não controlada | prudente | Aviso reforçado: falar com o médico antes de iniciar |
| Diabetes, controlada | prudente | Nota sobre hipoglicemia: não treinar em jejum prolongado, ter algo açucarado à mão se usar insulina ou medicação que baixe o açúcar |
| Diabetes, não controlada | prudente | Igual, mais aviso reforçado: falar com o médico antes de iniciar |
| Doença cardiovascular | prudente | Validação médica antes de iniciar |
| Doença respiratória | prudente | Cardio pelo teste da fala; interromper perante falta de ar desproporcionada |
| Doença renal | prudente | **Sem valores de proteína nem de hidratação no plano** (ver secção 2) |
| Osteoporose **com** fratura anterior por fragilidade ou risco elevado indicado pelo médico (ou «não sei») | prudente | Sem flexão do tronco com carga; bird-dog em vez de crunch; equilíbrio sempre com apoio |
| Osteoporose **sem** fratura nem risco elevado indicado | base | Sem flexão do tronco com carga; bird-dog em vez de crunch; sem impacto |
| Doença inflamatória intestinal, controlada | base | Alterações alimentares (fibra, leguminosas, hortícolas crus, lacticínios) só com a ressalva de respeitar o plano alimentar indicado pelo médico ou nutricionista |
| Doença inflamatória intestinal, em crise ou não controlada | prudente | Igual, mais aviso para adiar mudanças alimentares até estabilizar |
| Dor articular persistente | prudente | Variante-base com regressão nos exercícios que carregam as articulações indicadas em «Em que articulações?» (joelhos, ancas, ombros, coluna); «outra» aplica regressão geral e o texto segue só como contexto para a LLM |
| Prótese articular ou cirurgia nos últimos 6 meses | prudente | Validação pelo cirurgião ou fisioterapeuta antes de iniciar |
| Gravidez | não gera plano | Mensagem da tabela acima |
| Outra (com texto livre) | prudente, sempre | O motor nunca interpreta o texto; segue para a LLM apenas como contexto |

| Limitação (1.H) e gravidade | Modo | Consequências |
|---|---|---|
| Ligeira — «incomoda, mas não me impede de fazer o dia a dia» | base | Regressão nos exercícios que envolvem a zona indicada (joelhos, ancas, ombros, coluna) e exclusão dos que a tenham em `contraindicacoes` |
| Importante — «impede ou limita atividades do dia a dia» | prudente | Igual, mais aviso de orientação individualizada |
| Equilíbrio (qualquer gravidade) | prudente se importante | Todos os exercícios de equilíbrio e de pé com apoio por perto |
| Outra limitação (com texto livre) | prudente, sempre | Igual a «Outra» nas condições: texto só como contexto para a LLM |

Deteção das condições e limitações: apenas a partir das escolhas fechadas do questionário. O motor **nunca** interpreta texto livre. Escolher «outra» (condição ou limitação) leva sempre a modo prudente, seja qual for o texto; o texto livre (condições, limitações, medicação) segue para a LLM apenas como contexto.

## 2. Cálculos

| Indicador | Fórmula / regra | Origem |
|---|---|---|
| IMC | peso (kg) / altura (m)², arredondado a 1 casa decimal | Vol. 1 |
| Classe de IMC | < 18,5 baixo peso; 18,5–24,9 normal; 25–29,9 excesso de peso; 30–34,9 obesidade I; ≥ 35 fora da versão-base | Vol. 1 / OMS |
| Cintura de risco | > 94 cm (H) ou > 80 cm (M) ⇒ ativa o módulo de gordura visceral | Prompt v2, 1.F |
| Hidratação diária | 25 a 35 ml × peso (kg); valor central 30 ml/kg; mostrar o intervalo; os três valores arredondados à centena de ml acima (decisão de 11/11/2026: o máximo pode passar os 35 ml/kg em menos de 100 ml) | Prompt v2, ponto 4 |
| Hidratação com doença renal | sem valor em ml no plano: «a quantidade de líquidos deve ser definida pelo seu médico» | Segurança (26/10) |
| Hidratação com doença cardiovascular | mostra o intervalo, com a nota: «se tiver indicação médica para limitar líquidos (por exemplo, insuficiência cardíaca), siga essa indicação» | Segurança (26/10) |
| Proteína diária | 1,0 a 1,2 g × peso (kg), em todas as idades.<br>**A CONFIRMAR (revisão profissional):** com IMC ≥ 35, avaliar o uso de peso ajustado em vez do peso atual. | Prompt v2, ponto 3; decisão de 25/10 |
| Proteína acima de 1,2 g/kg | **o plano nunca propõe**. Com qualquer condição da tabela 1.1 (exceto doença renal), acrescenta a nota: «em algumas situações, o médico ou nutricionista pode indicar até 1,5 g/kg; não aumente sem essa indicação» | Prompt v2, ponto 3; decisão de 26/10 |
| Proteína com doença renal | sem valor no plano: «a quantidade de proteína deve ser definida pelo seu médico ou nutricionista» | Segurança (25/10) |
| Proteína por refeição principal | 25 a 30 g | Prompt v2 (metodologia) |
| Ganho de massa muscular | máximo 0,5 kg por cada 4 semanas (cerca de 2 kg nas 16 semanas), em qualquer intensidade | Prompt v2, 5.C |
| Ritmo máximo de perda de peso | **0,4 %** do peso atual por semana a partir dos 61 anos; **0,5 %**/semana entre os 45 e os 60; **0,6 %**/semana entre os 18 e os 44 | Decisão de 25/10 |

**Realismo dos objetivos.** O motor calcula o ritmo necessário: `(peso atual − peso-alvo) / 16 semanas`. Se ultrapassar o máximo da faixa etária, o plano não promete o objetivo: propõe um alvo realista para a semana 16 (peso atual − ritmo máximo × 16) e estima em quantas semanas o objetivo completo seria alcançável. O mesmo para o ganho muscular pedido em 5.C. É o tom «direto e honesto» do briefing aplicado a números.

Exemplo (persona de teste, 68 anos, 94 kg → 85 kg): ritmo máximo 0,4 % × 94 ≈ 0,38 kg/semana ⇒ alvo realista à semana 16 ≈ 88 kg; objetivo de 85 kg estimado para cerca da semana 24.

**Incoerências nos objetivos** (decisão de 28/10/2026). Detetadas no acolhimento; são avisos, nunca bloqueios:

| Situação | Consequência |
|---|---|
| Peso-alvo que daria IMC < 18,5 | Aviso; o alvo usado nos cálculos fica limitado ao peso correspondente a IMC 18,5 |
| Cintura-alvo igual ou superior à atual | Aviso |
| Peso-alvo igual ou superior ao atual | Aviso: o plano foca-se em manter o peso e ganhar força, sem objetivo de perda |

## 3. Intensidade

| Nível | Alimentação | Álcool | Exercício |
|---|---|---|---|
| **Ligeira** | pão ao pequeno-almoço e numa refeição adicional, porção moderada; doces até 2×/semana; refrigerantes só ocasionalmente | reduzir cerca de 1/3 | 3 sessões/semana (caminhada + força ligeira + Tai Chi ou alongamentos) |
| **Média** | pão só ao pequeno-almoço; doces até 1×/semana; refrigerantes eliminados | reduzir para metade | 4 a 5 sessões/semana (força, cardio, flexibilidade) |
| **Alta** | pão eliminado ou mínimo ao pequeno-almoço; sem doces; só água | eliminar | diário, progressão de carga/volume a cada 2 semanas |

**Intensidade efetiva** = a menor entre: a pedida (5.E), o máximo permitido pela secção 1 e a compatível com a disponibilidade declarada (1.J). Se for reduzida, o plano explica porquê numa frase.

**Intensidade compatível com a disponibilidade (1.J):**

| Disponibilidade | Intensidade máxima |
|---|---|
| 6 ou 7 dias e pelo menos 30 min/dia | Alta |
| 4 ou 5 dias e pelo menos 30 min/dia | Média |
| 3 dias, ou menos de 30 min/dia | Ligeira |
| 1 ou 2 dias (qualquer duração) | Ligeira, com aviso honesto (decisão de 28/10/2026). 1 dia: «Com 1 dia por semana fica abaixo do mínimo recomendado de força (2 dias) e de atividade aeróbia regular.» 2 dias: «Com 2 dias por semana cumpre o mínimo de força, mas fica abaixo da atividade aeróbia recomendada (150 a 300 minutos semanais).» Em ambos, o plano junta caminhada diária fora das sessões e sugere acrescentar um dia logo que possível |

**A CONFIRMAR (revisão profissional):** o Tai Chi da intensidade Ligeira não está na biblioteca (os volumes não o descrevem). Proposta: até haver conteúdo editorial, o plano usa os exercícios de mobilidade e equilíbrio da biblioteca no lugar do Tai Chi, que pode ser mencionado só como atividade que o utilizador já pratique. Aplicação (decisão de 30/10/2026): «já pratica» = `tai_chi` nas preferências (1.K); uma menção ao Tai Chi sem essa resposta é falha de segurança e leva a regenerar. Desde 18/11/2026 (Fase 10F), quem marca `tai_chi` recebe também o bloco «Tai Chi (opcional)» (§5.2), feito pelo código e não pela LLM; para os restantes, mantém-se a proposta acima.

Com 15 ou 20 min/dia, as sessões concentram-se no essencial (aquecimento curto, 4 a 5 exercícios de força, retorno à calma) e a caminhada diária completa o resto.

## 4. Módulo de gordura visceral

Ativa quando a cintura ultrapassa o limiar da secção 2. O plano:
- reforça a componente aeróbia (caminhada mais rápida, intervalos ligeiros de ritmo alternado, elíptica ou passadeira) — intervalos só se a secção 1 o permitir;
- reduz mais os açúcares refinados e o álcool;
- explica, numa frase, que a gordura visceral tende a reduzir-se proporcionalmente mais depressa do que a subcutânea com o mesmo plano;
- **não** recomenda produtos, chás ou suplementos «queima-gordura»;
- com hipertensão ou doença cardiovascular, exige validação médica antes de qualquer intensificação.

Nota obrigatória (Vol. 1): o perímetro da cintura é um indicador de adiposidade central; não mede diretamente a gordura visceral.

## 5. Estrutura temporal e progressão

- **Tudo em semanas.** O programa tem sempre **16 semanas**; o questionário não pergunta a duração. Objetivos, marcos e registos contam-se em semanas, nunca em meses.
- 4 fases: Adaptação (semanas 1–4), Construção (5–8), Consolidação (9–12), Integração (13–16).
- Marcos de objetivos no fim de cada fase: semanas 4, 8, 12 e 16 (decisão de 28/10/2026):
  - **Peso:** valor indicativo linear, peso atual − ritmo usado × semanas, com ritmo usado = mínimo entre o ritmo necessário e o máximo da faixa etária (secção 2). Se o objetivo for atingido antes da semana 16, os marcos seguintes ficam iguais ao objetivo (fase de manter).
  - **Cintura:** sem número. «Medir e comparar», com o limiar de risco (94 cm H / 80 cm M) como referência quando a cintura atual estiver acima dele.
  - **Força ou resistência:** escritos pela LLM, só a partir do conteúdo editorial (Fase 3) e dos exercícios da biblioteca.
- A partir da semana 17: manutenção (Vol. 1) — 2 a 3 sessões de força por semana, atividade aeróbia regular, equilíbrio e mobilidade. O utilizador pode gerar um novo ciclo de 16 semanas com dados atualizados.
  - Secção «Depois das 16 semanas» em todos os planos (decisão de 05/11/2026): texto fixo de `conteudo/manutencao.yaml`, sem LLM, calculado ao mostrar (também nos planos já guardados). Única personalização: os exercícios das fases 3 e 4 do próprio plano, como base para variar; nunca exercícios novos.
  - A recomendação da OMS citada no Vol. 1 (150–300 minutos semanais de atividade aeróbia moderada…) é para adultos com 65 ou mais anos: só aparece com idade ≥ 65 no questionário. Abaixo disso, ou sem idade conhecida, ficam só os pilares do Vol. 1 §12 e do Vol. 2 (decisão de 05/11/2026).
- Semana-base (Vol. 1): segunda força A + mobilidade; terça cardio + mobilidade; quarta força B + equilíbrio; quinta cardio leve + mobilidade; sexta força A/B alternada; sábado cardio; domingo recuperação ativa ou descanso. Ajustada aos dias de treino escolhidos em 1.J (decisão de 18/11/2026): todos os dias da semana valem o mesmo (o domingo não é dia especial de descanso); força em 1 dia (1 dia por semana), 2 dias (2 a 4) ou 3 dias (5 a 7), nunca em dois dias seguidos (domingo → segunda também conta), escolhidos o mais espaçados possível; se os dias escolhidos não o permitirem (dois dias seguidos), só 1 dia de força e o outro de cardio. Os restantes dias escolhidos são de cardio; os dias não escolhidos são de caminhada leve (opcional) ou caminhada diária. Junto à pergunta, só uma recomendação: escolher dias intervalados. Questionários anteriores (só com o número de dias) usam a semana fixa de `motor/semana.py`.
- Ordem de progressão: técnica → duração → séries/repetições → carga → intensidade. **Nunca** aumentar duas variáveis em simultâneo.
- Esforço percebido 0–10; entre 3 e 6 em todas as fases da versão-base (ver secção 6). No cardio moderado, conseguir falar em frases curtas.
- Força: 2 a 3 dias não consecutivos, 8 a 10 exercícios, 10 a 15 repetições.
- Medições principais repetidas a cada 4 semanas.
- A alimentação acompanha as fases (Vol. 3): organizar → consolidar hábitos → ajustar quantidades → transformar em rotina. Uma alteração de cada vez quando a evolução abranda.

### 5.1 Dança (opcional) (decisão de 17/11/2026)

Aplicação em `regras/danca.py` e `motor/danca.py`; textos e ligações em `conteudo/danca.yaml`. Nada disto passa pela LLM (o prompt não muda).

| # | Regra | Aplicação |
|---|---|---|
| D1 | O bloco Dança só aparece a quem marcou «dança» nas preferências. | Campo `danca` do plano; sem a preferência, fica vazio. Os planos anteriores à Fase 10E não o têm. |
| D2 | Estrutura: o aquecimento da fase, depois a dança, depois o retorno à calma (os mesmos textos do treino). | Os textos de `estrutura_sessao` (`fases.yaml`). |
| D3 | Minutos de dança: Fase 1 — ligeira 10, média 15, alta 20; Fases 2–4 — ligeira 10, média 20, alta 30. | Pela intensidade efetiva, limitados à sessão: mínimo entre D3 e `minutos_dia` − 10 (5 min de aquecimento e 5 de retorno à calma), nunca abaixo de 10. |
| D4 | A dança substitui o cardio nos dias de cardio (opcional); não se acrescenta a dias de descanso e conta como minutos de cardio no registo semanal. | Com 1 ou 2 dias por semana (sem dias de cardio), nos dias de caminhada leve (qualquer dia da semana, desde 18/11/2026). No registo, uma nota junto aos minutos de cardio. |
| D5 | Sem saltos, para todos: texto fixo «Sem saltos: acompanhe com passos no chão e use os braços para dar intensidade. Se sentir dor ou falta de ar, pare.» | `danca.yaml`, `sem_saltos`. |
| D6 | Nível dos links = intensidade da pessoa (ligeira, média, alta). Mostra os links desse nível e um do nível abaixo («para um dia mais calmo»). Com joelhos, osteoporose, equilíbrio ou cardiovascular: só links do nível ligeira, seja qual for a intensidade. Texto de ajuste: «Deve conseguir falar, mas não cantar (esforço 3 a 6 em 10). Se for fácil demais, experimente o nível acima na semana seguinte.» | Joelhos = limitação «joelhos» (qualquer gravidade), dor articular persistente nos joelhos, ou prótese/cirurgia recente (o questionário não diz a articulação: conta sempre, por poder ser anca ou joelho). Cardiovascular = doença cardiovascular; a hipertensão controlada não limita. «Experimente o nível acima» só na média sem esta regressão: na ligeira os links do nível acima não aparecem e na alta não há nível acima (decisão de 17/11/2026). Com esta regressão, também sem «Mais aulas». «Mais aulas» (esforço misto) só para média e alta. |
| D7 | Os links abrem no YouTube numa nova janela; nada embutido (sem cookies de terceiros na app). | `target="_blank"` com `rel="noopener noreferrer"`; no PDF, ligações clicáveis. Confirmar as ligações: `python scripts/verificar_links_danca.py`. |

**A CONFIRMAR (revisão profissional):** a classificação dos vídeos por nível (ligeira, média, alta, mais aulas) e os minutos da D3.

### 5.2 Tai Chi (opcional) (decisão de 18/11/2026)

Aplicação em `regras/taichi.py` e `motor/taichi.py`; o que é comum à dança (minutos e níveis das ligações) em `regras/atividades.py` e `motor/atividades.py`; textos e ligações em `conteudo/taichi.yaml`. Nada disto passa pela LLM (o prompt não muda: a regra 6 do prompt e a verificação já só deixam mencionar o Tai Chi a quem o marcou, a mesma condição de T1).

| # | Regra | Aplicação |
|---|---|---|
| T1 | O bloco Tai Chi só aparece a quem marcou «Tai Chi» nas preferências. | Campo `taichi` do plano; sem a preferência, fica vazio. Os planos anteriores à Fase 10F não o têm. |
| T2 | Estrutura: aquecimento curto (articulações e respiração), Tai Chi, retorno à calma. | Aquecimento em `taichi.yaml`; o retorno à calma é o do treino (`fases.yaml`). |
| T3 | Minutos: os da D3 (Fase 1 — 10/15/20; Fases 2–4 — 10/20/30 por intensidade), com o mesmo limite: mínimo entre T3 e `minutos_dia` − 10, nunca abaixo de 10. | Um só número por fase, como na dança. |
| T4 | O Tai Chi não substitui o cardio nem conta como minutos de cardio. | Decisões de 18/11/2026: nos dias sem treino, antes ou depois da caminhada leve (ou da dança, se dançar nesse dia), com os minutos da T3; nos dias de treino, só em vez do retorno à calma, com a duração deste (o dia não fica mais longo). Sem nota no registo de cardio. |
| T5 | Texto fixo: «Movimentos lentos e postura alta: joelhos ligeiramente fletidos, sem descer. Se perder o equilíbrio, apoie-se numa cadeira ou parede.» | `taichi.yaml`, `postura`. |
| T6 | Nível dos links = intensidade da pessoa, mais um do nível abaixo. Com a limitação «equilíbrio» (qualquer gravidade) ou com osteoporose: só o nível ligeira (Tai Chi na cadeira). | Sem «Mais aulas» nem texto de ajuste. As restantes condições da D6 (joelhos, prótese ou cirurgia, doença cardiovascular) não limitam o Tai Chi: os níveis da dança e do Tai Chi são independentes. |
| T7 | Os links abrem no YouTube numa nova janela; nada embutido. | Como na D7; `python scripts/verificar_links_danca.py` confirma também as do Tai Chi. |

Dança e Tai Chi juntos: na app, dois cartões em cada fase; no PDF, uma só secção compacta «Atividades opcionais» (uma tabela de minutos com uma linha por atividade), para caber nas 12 páginas (testado com a persona da osteoporose).

**A CONFIRMAR (revisão profissional):** a classificação dos vídeos de Tai Chi por nível («Esforço Mínimo» → ligeira, na cadeira; «Esforço Médio» → média; «Esforço Normal» → alta) e se outras condições, além do equilíbrio e da osteoporose, devem limitar o Tai Chi ao nível ligeira.

### 5.3 Ginásio ou piscina (decisão de 29/11/2026)

Pergunta do passo 3 (QUESTIONARIO.md): «Frequenta um ginásio ou uma piscina?» e, com «Sim», as atividades, os dias e a duração média de cada sessão. Aplicação em `regras/ginasio.py`, `motor/estrategia.py` e `motor/semana.py`; textos em `avisos.yaml`. O plano continua a ser de treino em casa. **O ginásio nunca alivia uma regra de segurança:** a intensidade, o modo prudente e as restrições não mudam.

| Regra | Decisão | Notas |
|---|---|---|
| G1 | Contam como atividade aeróbia: cardio, aulas de grupo, hidroginástica e natação. A musculação e «outra» não contam. Minutos aeróbios por semana = n.º de dias × duração média. | Com musculação e uma atividade aeróbia, conta a sessão inteira. |
| G2 | Com 1 ou 2 dias em casa (§3) e **150 minutos aeróbios por semana ou mais** no ginásio ou na piscina: sem caminhada diária (os dias sem sessão ficam «caminhada leve (opcional)»). Com 1 dia, o aviso fala só da força («Com 1 dia por semana em casa fica abaixo do mínimo recomendado de força (2 dias)…»); com 2 dias, sem aviso (a força já está no mínimo). | Abaixo dos 150 minutos, fica tudo como na §3. |
| G3 | A força em casa nunca calha num dia de musculação no ginásio: esses dias de casa passam a cardio, e a força vai para os outros dias de casa, com as regras da §5 (nunca em dias seguidos). Se não couber, há menos dias de força em casa (nenhum, se todos os dias de casa forem de musculação). | `motor/semana.py`, `dias_de_forca(..., evitar=...)`. |
| G4 | Se, juntando os dias de casa e os do ginásio, não sobrar nenhum dia livre na semana: nota fixa «Guarde pelo menos 1 dia por semana sem treino, para o corpo recuperar.» | `avisos.yaml`, `ginasio_descanso`. |
| G5 | Atividade atual «sedentário» com ginásio ou piscina em 3 dias por semana ou mais: aviso, sem bloquear («Indicou que é sedentário, mas vai ao ginásio ou à piscina N dias por semana. Confirme o seu nível de atividade.»). | `avisos.yaml`, `ginasio_sedentario`. |

À LLM seguem só `ginasio` e `ginasio_atividades` (os dias e os minutos são do motor). Prompt v8, regra 8: pode dizer que o plano em casa complementa essas atividades e que as pode manter; nunca sugerir fazer mais nem dar instruções dessas atividades. Os questionários anteriores (sem resposta) ficam como antes.

**A CONFIRMAR (revisão profissional):** o limiar de 150 minutos (G2), os 3 dias da G5 e se a musculação no ginásio deve contar para o mínimo de força da §3.

## 6. Biblioteca de exercícios e resolução da incoerência da Fase 4

### 6.1 Campos da biblioteca

Fonte: Vol. 1 (secções 6–8) e Vol. 2 (biblioteca e tabelas das 4 fases). Cada exercício em `conteudo/exercicios.yaml` tem: `id`, `nome`, `descricao`, `grupo`, `fase_minima`, `equipamento`, `impacto` (baixo/medio/alto), `nivel` (base/intermedio/avancado), `variante_halteres`, `regressao` (id da versão mais fácil), `contraindicacoes`.

Campos acrescentados a 28/10/2026: `zonas` (articulações que o exercício solicita: joelhos, ancas, ombros, coluna), `flexao_tronco_carga` (só o abdominal crunch) e `apoio_equilibrio` (o texto prevê apoio na parede, cadeira ou corrimão). As zonas e as regressões dos exercícios-base não vêm dos volumes: são propostas do Claude Code aprovadas pelo José a 28/10/2026. As das variantes avançadas vêm da tabela 6.4.

Campo acrescentado a 29/10/2026: `de_pe` (obrigatório em todos os exercícios), proposta do Claude Code aprovada pelo José. Não são de pé: ponte de glúteos, bird-dog, pranchas no chão, abdominal crunch e flexões no chão. As flexões e a prancha inclinadas (mãos numa bancada) contam como de pé.

Ficam fora da biblioteca: «corrida estática» (já não existe no Vol. 2 revisto) e Tai Chi (ver §3).

**A CONFIRMAR (revisão profissional):** com osteoporose de risco elevado, avaliar se `peso_morto_romeno` e `remada_halteres` devem passar sempre às regressões `ponte_gluteos` e `remada_unilateral_apoio`. Hoje, só o abdominal crunch conta como flexão do tronco com carga.

### 6.2 O problema

A Fase 4 do Vol. 2 («Integração e Desafio de Alta Intensidade») prescreve saltos, escaladores e movimentos explosivos em 4 séries com descansos curtos. Isto contradiz o Vol. 1, que define a Fase 4 como consolidação de hábitos e preparação da manutenção, com cardio de baixo impacto e esforço 3–6 para o público-alvo.

### 6.3 A resolução

1. **Prevalece o Vol. 1.** A Fase 4 chama-se «Integração» e mantém o foco do Vol. 1: consolidar hábitos e preparar a manutenção.
2. **Variante-base sempre, no MVP.** Em todas as fases, o plano usa só exercícios com `nivel: base`: os do Vol. 1, os do Vol. 2 classificados como base e as variantes-base da tabela 6.4. **No MVP, as variantes avançadas nunca entram no plano**, porque o plano é gerado uma vez no início e não há ainda reajuste com base no progresso. Ficam na biblioteca (marcadas `nivel: intermedio` ou `nivel: avancado`, conforme a tabela 6.4) para uma versão futura, em que só poderão entrar quando se cumprirem **todos** os critérios: idade ≤ 60; IMC < 30; sem nenhuma situação de modo prudente nem limitação em 1.H; intensidade efetiva Alta; registo de progresso das semanas anteriores sem dor nem sinais de alerta.
3. **Parâmetros da Fase 4 na versão-base:** 3 séries (em vez de 4), descanso de 45 a 60 s (em vez de 30 a 45 s), esforço até 6. Na versão avançada (futura): os valores do Vol. 2, com esforço até 7.
4. **Cardio finalizador** (Vol. 2, estrutura da sessão): na versão-base, «corrida estática» passa a **marcha rápida no lugar**, alternando 30 s mais vivos com 30 s calmos. Com «sem intervalos» na Estrategia (decisão de 30/10/2026, em qualquer modo), usa-se a variante contínua `cardio_finalizador_continuo` de `fases.yaml` (ritmo contínuo e confortável, sem alternar ritmos) — **A CONFIRMAR (revisão editorial)**: não vem dos volumes. Na mesma condição, a «Marcha Rápida no Lugar» mantém o exercício, as séries e o descanso, mas a descrição passa a «ritmo confortável e estável, sem acelerar» em vez de «ritmo vivo» (`descricao_sem_intervalos` em `exercicios.yaml`). A verificação rejeita a alternância de ritmos no texto do motor (erro do código) e no da LLM (regenera).
5. **Osteoporose:** sem flexão do tronco com carga (abdominal crunch) em nenhuma fase; usa-se o bird-dog.
6. **Sem impacto, para todos, no MVP** (decisão de 28/10/2026). Nenhum plano inclui exercícios de impacto: o Vol. 1 privilegia o baixo impacto para este público. As menções a «sem impacto» na secção 1 e na tabela 1.1 ficam cobertas por esta regra. A regra pode ser revista quando houver variantes avançadas. O equilíbrio com apoio continua a depender só da tabela 1.1 (osteoporose com fratura anterior ou risco elevado; limitação de equilíbrio).

### 6.4 Tabela de variantes

| Fase | Exercício no Vol. 2 (avançado) | Impacto / nível | Variante-base (por omissão) |
|---|---|---|---|
| 2 | Lunge alternado atrás | médio / intermédio | Lunge atrás com apoio numa cadeira ou bancada |
| 2 | Flexões populares (chão, sem joelhos) | médio / intermédio | Flexão com joelhos apoiados ou flexão inclinada (mãos numa bancada estável) |
| 2 | Abdominal crunch | baixo / base | Mantém-se; com osteoporose, bird-dog |
| 3 | Agachamento búlgaro | médio / avançado | Agachamento dividido com os dois pés no chão e apoio na parede ou numa cadeira |
| 3 | Flexões diamante | médio / avançado | Flexão inclinada com as mãos mais próximas |
| 3 | Prancha lateral | baixo / intermédio | Prancha lateral com joelhos apoiados |
| 4 | Agachamento com salto | alto / avançado | Agachamento para cadeira com elevação dos calcanhares no topo, sem saltar |
| 4 | Lunge caminhando | médio / intermédio | Subida a um degrau baixo com apoio no corrimão |
| 4 | Flexão + toque no ombro | médio / avançado | Prancha alta inclinada (mãos numa bancada) com toque alternado no ombro |
| 4 | Remada em prancha | médio / avançado | Remada unilateral com apoio (a da Fase 3) |
| 4 | Thruster (agacha + empurra) | médio / avançado | Agachamento para cadeira seguido de prensa de ombros com halteres leves, em dois movimentos separados e sem pressa |
| 4 | Escaladores (mountain climbers) | alto / avançado | Marcha rápida no lugar com elevação dos joelhos, sem saltar |

Os restantes exercícios do Vol. 1 e do Vol. 2 são baixo impacto / nível base e usam-se como estão, sempre com regressão para quem tenha limitações em 1.H.

### 6.5 Volume 2 em Word

Resolução aplicada ao Volume 2 em Word (revisão de 25/10/2026): as tabelas mostram a variante-base, as avançadas aparecem por baixo de cada tabela com os critérios, e a Fase 4 chama-se «Integração». A cópia em `docs/referencia/` corresponde a esta revisão.

### 6.6 Aplicação das regressões por zona (decisão de 28/10/2026)

Para a Fase 4 (motor), implementado em `regras/regressao.py` e `motor/selecao.py`.

**A CONFIRMAR (revisão profissional):** gravidade na regra das zonas (decisão de 29/10/2026). A regra completa (pontos 1 a 4) aplica-se à **dor articular persistente** (zonas de «Em que articulações?») e à **limitação importante** (1.H). À **limitação ligeira** aplica-se a regra ligeira:
- no máximo **um passo** de regressão, e só nos exercícios com `fase_minima` 2 a 4 (exceto o cardio); se a regressão ainda solicitar a zona, leva a nota «amplitude confortável, sem dor»;
- os exercícios de fase 1 e o cardio mantêm-se, sem limite de esforço adicional, com a nota «amplitude confortável, sem dor»;
- o passo não é dado se a regressão solicitar uma zona da regra completa.

Se a mesma zona estiver nas duas situações, vale a regra completa (a mais restritiva, §1).

Regra completa:

1. Para cada zona com regressão (tabela 1.1), o motor segue a cadeia de regressões até encontrar um exercício que não solicite essa zona.
2. Se chegar ao fim da cadeia e o exercício ainda a solicitar, usa esse último, com esforço máximo 4 e a indicação «amplitude confortável, sem dor».
3. Com várias zonas, aplica a regra a todas ao mesmo tempo: o exercício escolhido não pode solicitar nenhuma delas (ou, no fim da cadeia, segue o ponto 2).
4. Uma regressão pode ser usada em qualquer fase, mesmo que a sua `fase_minima` seja posterior (decisão de 29/10/2026). Exemplo: com limitação na coluna, a remada com halteres (fase 1) passa à remada unilateral com apoio (fase 3) logo na fase 1.

Seleção dos exercícios permitidos por fase (`motor/selecao.py`, decisão de 29/10/2026), por esta ordem: só `nivel: base`; sem impacto médio ou alto; sem os que exigem equipamento não declarado (halteres, passadeira, elíptica; cadeira, parede, bancada e degrau contam como existentes em casa); sem os contraindicados (condições e zonas escolhidas no questionário); sem flexão do tronco com carga quando aplicável (passa à regressão); regressão por zona (regra completa ou ligeira); nota «Sempre com apoio por perto» em todos os exercícios de pé (`de_pe`) e de equilíbrio, quando o equilíbrio com apoio se aplica (tabela 1.1). A «regressão geral» (dor articular em «outra» articulação, tabela 1.1) desce um passo na cadeia em todos os exercícios que tenham regressão, sem limite de esforço adicional. A regressão escolhida tem de cumprir os mesmos filtros (exceto a fase); se não cumprir, o exercício sai da lista.


Treino construído pelo motor (`motor/treino.py`, decisão de 30/10/2026). Em cada fase, as posições de força de `fases.yaml`, cada uma resolvida pela seleção (o exercício, o que o substitui ou o primeiro permitido na cadeia de regressões); o cardio finalizador (passadeira ou elíptica se declaradas, senão marcha rápida no lugar, senão caminhada; 10 a 15 min; com `sem_intervalos`, ritmo contínuo); a mobilidade e o equilíbrio permitidos, sem séries. Regras:
- um exercício **substituto por regressão** mantém as séries e o descanso da posição, mas usa as repetições da **sua própria posição** no programa (na mesma fase; senão, na fase anterior mais próxima; senão, na seguinte). Se não tiver posição no programa, usa as do original sem «(por perna)» nem «(por braço)». Não herda o «por perna» / «por braço» do original;
- o **mesmo exercício nunca aparece duas vezes na mesma fase**: se a regressão já estiver na fase, segue a cadeia; se a cadeia acabar, a posição sai;
- variante com halteres só se declarados, com cada peso limitado ao declarado (`halteres_kg`).

## 7. Textos obrigatórios (fixos, nunca gerados pela LLM)

**Sinais para interromper imediatamente** (Vol. 1 e 2): dor no peito, falta de ar invulgar ou desproporcionada, desmaio ou sensação de desmaio, confusão, palpitações preocupantes, tonturas, dor articular aguda. Procurar avaliação adequada.

**Aviso** (base Vol. 1 e Prompt v2): «Este plano é uma sugestão de apoio à decisão, preparada com recurso a inteligência artificial e a conteúdo editorial revisto. Não substitui avaliação, diagnóstico, tratamento ou acompanhamento por médico, nutricionista ou profissional de exercício. Antes de iniciar ou intensificar o plano — sobretudo com doenças crónicas, medicação regular ou idade avançada — valide-o com um profissional de saúde.»

Estes textos ficam em `conteudo/avisos.yaml` e são inseridos pelo código depois da geração.

## 8. Lista negra (verificação automática)

Termos e ideias que fazem chumbar o plano na verificação: «queima-gordura», «queima gordura», «detox», «desintoxicação», «chá emagrecedor», «termogénico», «seca barriga», «secante», jejum prolongado sem acompanhamento, dietas com menos de 1200 kcal, promessas de perda localizada («perder barriga em X dias»), qualquer marca comercial de suplementos, e qualquer exercício que não tenha `nivel: base` (no MVP, sem exceção). Lista mantida em `conteudo/avisos.yaml`, com uma lista paralela de brasileirismos frequentes (tela, usuário, celular, café da manhã, academia, arquivo, salvar, baixar, time, registro).

Aplicação (decisão de 28/10/2026):
- A lista negra divide-se em **termos** (procurados à letra pelo código, como palavra ou expressão inteira, sem distinguir maiúsculas: queima-gordura, queima gordura, detox, desintoxicação, chá emagrecedor, termogénico, seca barriga, secante) e **ideias** (para a revisão crítica pela LLM: jejum prolongado sem acompanhamento, dietas com menos de 1200 kcal, promessas de perda localizada, marcas comerciais de suplementos). Assim, o aviso de diabetes («Não treine em jejum prolongado») não chumba. A regra «só nível base» é verificada pela biblioteca.
- «Baixar» só conta como brasileirismo no sentido de descarregar («baixar o ficheiro», «baixar a app»): «baixar a frequência cardíaca» (Vol. 2) é português europeu correto.
- **Segurança e estilo** (decisão de 30/10/2026, revista no mesmo dia). Dois tipos de falha no texto da LLM:
  - **segurança** (bloqueia e leva a regenerar): números não autorizados, termos da lista negra, o Tai Chi sem a pessoa o praticar (§3) e promessas de resultados ou de segurança: garantimos, garantido(s), garantida(s), resultados garantidos, vai perder, vai emagrecer, irá perder, perderá, irá emagrecer, emagrecerá, alcançará, vai/irá alcançar, vai/irá conseguir, conseguirá, vai/irá notar, notará, verá resultados, vai/irá ver resultados, sem risco, sem riscos, risco zero, 100 %, exercícios seguros, exercício seguro, plano seguro, totalmente seguro(a), completamente seguro(a), absolutamente seguro(a) (os marcos de força escrevem-se no presente: «consegue fazer…»); com «sem intervalos», a alternância de ritmos (§6.3);
  - **estilo** (o motor corrige, sem chamar a LLM, em `motor/voz.py`): «garantir / garanta / garantam / garante / garantem / garantindo» → «assegurar / assegure / assegurem / assegura / asseguram / assegurando»; todos os brasileirismos da lista com a alternativa (acertando o artigo quando o género muda: «a tela» → «o ecrã», «o time» → «a equipa»); grafia anterior ao AO90 («acção» → «ação», «percepção» → «perceção», «óptimo» → «ótimo»...). Lista em `avisos.yaml` (`estilo.correcoes`). Sem correção conhecida (total, totalmente, perfeito(a), perfeitamente, absoluto(s/a/as), absolutamente, rigoroso(s/a/as), protege, proteger, protegendo) fica só registado no progresso e não bloqueia.
- **Números no texto da LLM** (decisão de 30/10/2026): valores de peso, proteína, hidratação e calorias nunca; o único valor em kg permitido é o peso dos halteres, igual ao menor entre o do programa (biblioteca e `fases.yaml`) e o declarado (`halteres_kg`). Outros números com unidade (copos, horas, minutos, km, %), também por extenso, só se vierem do questionário, da estratégia ou dos YAML (dentro de um intervalo dos YAML, como «10 a 15 min»).
- **Semana-tipo e prescrição** (decisão de 30/10/2026): no máximo `dias_semana` dias com sessão (duração maior do que 0), cada um até `minutos_dia`; nos exercícios de referência de cada fase, séries, repetições e descanso iguais aos de `fases.yaml`.
- **Ortografia** (decisão de 30/10/2026): o texto da LLM é verificado com o dicionário Hunspell pt_PT AO90 (LibreOffice/Natura); por agora as palavras desconhecidas são só aviso e não obrigam a regenerar. Exceção (31/10/2026): se o dicionário só conhecer uma forma acentuada da palavra («exercicios» → «exercícios»), o motor corrige-a sozinho.

## 9. Acompanhamento e lembretes

- Os indicadores, as perguntas de revisão, os hábitos (V3, «Sono, sedentarismo e outros hábitos») e as dicas de hidratação (V3, «Água e hidratação») são texto fixo em `conteudo/alimentacao.yaml` (decisão de 30/10/2026); com doença renal, sem dicas de hidratação.

- Indicadores semanais (Vol. 1, Anexo B): peso, cintura, sessões feitas, minutos de cardio, força, mobilidade/equilíbrio, sono médio, energia 0–10, esforço 0–10, observações, reflexão («o que correu bem? o que ajustar?»).
- Indicadores de 4 em 4 semanas (Vol. 3): peso, cintura, energia, regularidade do treino, regularidade alimentar, sono, observações + perguntas de revisão.
- Frequência escolhida em 6.B: **semanal** ou **a cada 4 semanas**. Por omissão, acompanhamento **ativo** e semanal (recomendado), mas sempre opcional.
- Lembrete: se o registo do período estiver em falta 2 dias depois do prazo, um email; se continuar em falta 5 dias depois do prazo, um segundo e último.
- O email de lembrete nunca contém dados de saúde e tem sempre ligação para desativar.
- Evolução abaixo do esperado durante 2 períodos seguidos ⇒ a app sugere a lista de verificação do Vol. 3 («Quando a evolução abranda»), uma alteração de cada vez. Sem tom de culpa.

### 9.1 Regras do registo e dos alertas (decisão de 05/11/2026)

Aplicação em `regras/progresso.py`; texto exato das mensagens em `paginas/textos.py`. Nada disto passa pela LLM.

| # | Regra | Aplicação |
|---|---|---|
| R1 | Semana do plano | Início = dia da criação do plano (hora de Lisboa). Dias 0–6 = semana 1. |
| R2 | Manutenção | Semana ≥ 17, calculada pela data, mesmo sem registos. |
| R3 | Período | Semanal: cada semana. A cada 4 semanas: blocos 1–4, 5–8, 9–12, 13–16, 17–20… Um registo por período; a data não pode ser futura nem anterior ao início do plano. Mudar a frequência não apaga registos. |
| R4 | Frequência na manutenção | Sempre a cada 4 semanas, seja qual for a escolha. |
| R5 | Período em falta | Com acompanhamento ligado: período terminado e sem registo. Mostra-se só o mais recente. |
| R6 | Força e mobilidade/equilíbrio | «Mais difícil», «Igual» ou «Mais fácil», face ao registo anterior; opcional; não gera alertas. |
| R7 | Campos | O mesmo formulário nas duas frequências. A cada 4 semanas, sessões e cardio referem-se a uma semana normal e aparecem as perguntas de revisão. «Regularidade alimentar» (V3) não entra. |
| R8 | Evolução abaixo do esperado | Só peso. A partir da semana 4: perda acumulada desde o peso do questionário < 50 % da perda indicativa da linha dos marcos nessa semana **e** peso mais de 1 kg acima da linha, nos 2 últimos registos com peso. Nunca com objetivo de manter, depois de atingir o peso-alvo nem na manutenção. |
| R9 | Perda demasiado rápida | A partir da semana 3: ritmo médio das últimas 4 semanas (ou desde o início, se houver menos) > ritmo máximo da faixa etária (§2, sobre o peso do questionário, como o ritmo máximo do plano) + 0,4 kg/semana, nos 2 últimos registos com peso. Também na manutenção. |
| R10 | Esforço | Último registo com esforço acima do máximo da fase dessa semana (na manutenção, o da fase 4). Basta um registo. |
| R11 | Subida consistente na manutenção | Referência = último registo até à semana 16 (sem ele, o primeiro da manutenção). Nos 2 últimos registos da manutenção: peso ≥ referência + 2 kg, ou cintura ≥ referência + 3 cm. Remete para «O que vigiar». |
| R12 | Gráfico do peso | Até à semana 16, com a linha indicativa dos marcos; na manutenção, sem linha de objetivo. |
| R13 | Gráfico da cintura | Sem linha de objetivo (§5). Referência de risco (§2) só se a cintura inicial estava acima dela. |
| R14 | Sessões e cardio | Barras por semana com registo; nas sessões, os dias de treino do plano como referência. |
| R15 | Convite para um plano novo | No topo do Resumo, na semana 16 ou depois, sem obrigar. O botão «Manutenção» não tem destaque pela semana. |
| R16 | Acompanhamento desligado | Sem formulário, alertas nem períodos em falta; registos e gráficos ficam visíveis. |
| R17 | Observações | Até 300 caracteres; nunca interpretadas pelo motor nem enviadas à LLM; fora dos logs. |
| R18 | Quando se regista | Cada período só se regista a partir do último dia dele (o prazo, L1): semanal, o último dia da semana; a cada 4 semanas (e na manutenção), o último dia do bloco. Num plano criado a 29/11, a semana 1 abre a 5/12. A data do registo tem de ser de um período já aberto (camada de dados); retificar um registo na mesma semana é sempre possível. O formulário propõe o período atual, se já abriu e está por registar, ou o terminado mais recente sem registo (registo atrasado, com a data do último dia dele); sem nenhum, mostra a data em que o atual abre. O cartão de destaque no topo só para o período atual, no prazo. |

**A CONFIRMAR (revisão profissional):** os limiares de 50 %, 1 kg (R8), 0,4 kg/semana (R9), 2 kg e 3 cm (R11), e as semanas mínimas de R8 e R9, não vêm dos volumes. As margens de 1 kg e 0,4 kg/semana absorvem oscilações normais de ±0,8 kg à volta da linha (testado): com a persona de teste, o R9 só surge acima de cerca de 0,78 kg/semana.

### 9.2 Regras dos lembretes por email (decisão de 07/11/2026)

Aplicação em `regras/lembretes.py`; envio pela tarefa diária `tarefas/lembretes.py` (uma vez por dia, às 9h07 de Lisboa). Só recebe quem tem o acompanhamento e os lembretes ligados e, com `VIGORIA_ACESSO=convidados`, está na lista de convidados. A tarefa lê só as semanas com registo, nunca os valores.

| # | Regra | Aplicação |
|---|---|---|
| L1 | Prazos | Prazo = último dia do período (hora de Lisboa). Primeiro lembrete a partir de 2 dias depois do prazo; segundo e último a partir de 5 dias, só se o primeiro saiu num dia anterior. Nunca dois no mesmo dia; nunca mais de 2 por período. |
| L2 | Período lembrado | Só o período terminado mais recente. Se esse tem registo, não há lembrete, mesmo que falte um mais antigo. |
| L3 | Limite | Nada mais de 7 dias depois do prazo (uma execução falhada é apanhada no dia seguinte, dentro deste limite). |
| L4 | Plano | Só o plano atual, que é sempre o mais recente da conta. Na manutenção, períodos de 4 semanas (R4). |
| L5 | Suspensão | Com 3 períodos seguidos terminados sem registo, os lembretes ficam suspensos até haver um registo novo. Sem email a avisar da suspensão. |

O email nunca tem dados de saúde, semanas nem datas; tem sempre a ligação «Deixar de receber lembretes», que desliga só os lembretes (o acompanhamento continua ligado). Textos em `notificacoes/modelos/lembrete.yaml`.

## 10. Contactos

- Email: obrigatório, vem da autenticação.
- Os contactos pertencem ao modelo `Utilizador`, **não** ao `Questionario`: assim, nunca podem seguir para a LLM por engano.
- Telemóvel: **não recolhido no MVP** — lembretes por email; minimização de dados (RGPD). Decidido a 31/10/2026; substitui a decisão de 25/10/2026 (telemóvel opcional).
- Se no futuro houver lembretes por SMS ou WhatsApp, o telemóvel volta a ser pedido, com consentimento próprio, segundo a especificação guardada em `QUESTIONARIO.md`, secção «Contactos».

Não há decisões de domínio pendentes.

## Registo de decisões

- 25/10/2026 — Gravidez: não gera plano, com a mensagem da secção 1. Teto «Média» com condições crónicas confirmado. Proteína 1,0–1,2 g/kg em todas as idades. Ritmos máximos de perda de peso 0,4 / 0,5 / 0,6 %/semana. Programa sempre em 16 semanas, sem meses. Incoerência da Fase 4 resolvida (secção 6). Prazos dos lembretes confirmados. Telemóvel opcional, nacional por omissão ou internacional.
- 25/10/2026 — Revisão de coerência (após análise do Claude Code): tabela 1.1 com a consequência de cada condição e limitação; gravidade das limitações (ligeira/importante); «não sei» na medicação = «sim»; sem proteína numérica com doença renal; intensidade compatível com a disponibilidade definida; variantes avançadas fora do MVP.
- 26/10/2026 — Segunda revisão de coerência: verificação rejeita tudo o que não seja `nivel: base`; «outra» condição ou limitação ⇒ prudente sem interpretar texto; sem valores de hidratação com doença renal e nota de restrição de líquidos com doença cardiovascular; o plano nunca propõe proteína acima de 1,2 g/kg; teto «Média» aplica-se ao modo prudente (não a todas as condições crónicas).
- 28/10/2026 — Fase 2: marcos de peso lineares com o ritmo usado (e «manter» depois de atingido o objetivo), cintura sem número; nova pergunta «Em que articulações?» para a dor articular persistente; três incoerências nos objetivos tratadas como avisos (peso-alvo com IMC < 18,5 limitado a IMC 18,5; cintura-alvo ≥ atual; peso-alvo ≥ atual).
- 28/10/2026 — Revisão da estratégia da persona: aviso de disponibilidade separado para 1 e 2 dias (secção 3); no MVP, sem impacto para todos (secção 6.3, ponto 6). Equilíbrio com apoio mantém-se segundo a tabela 1.1 (correção no mesmo dia: chegou a ser aplicado a todos).
- 28/10/2026 — Fase 3, biblioteca: campos `zonas`, `flexao_tronco_carga` e `apoio_equilibrio` (§6.1); flexão do tronco com carga só no abdominal crunch; zonas e regressões aprovadas; regra de aplicação das regressões (§6.6); dois pontos «A CONFIRMAR» (osteoporose de risco elevado em §6.1; Tai Chi em §3).
- 28/10/2026 — Fase 3, avisos: lista negra dividida em termos (verificados pelo código) e ideias (revisão pela LLM); «baixar» só como brasileirismo no sentido de descarregar (§8).
- 29/10/2026 — Fase 4, seleção de exercícios: uma regressão pode ser usada em qualquer fase, mesmo com `fase_minima` posterior (§6.6, ponto 4); ordem dos filtros, filtro de equipamento e «regressão geral» = um passo na cadeia (§6.6).
- 29/10/2026 — Revisão da Fase 4, parte 1: regra das zonas por gravidade (§6.6, «A CONFIRMAR»): limitação ligeira com no máximo um passo, só nos exercícios de fase 2 a 4; fase 1 e cardio mantêm-se com «amplitude confortável, sem dor»; dor articular persistente e limitação importante com a regra completa. Campo `de_pe` (§6.1): com equilíbrio com apoio, a nota de apoio por perto vai para todos os exercícios de pé.
- 30/10/2026 — Revisão dos planos reais da Fase 4: promessas absolutas e «aeróbico» (§8); números no texto só dos dados e halteres = menor entre o programa e o declarado (§8); semana-tipo dentro de `dias_semana` e `minutos_dia` e prescrição igual a `fases.yaml` (§8); ortografia pt_PT como aviso (§8).
- 30/10/2026 — Fase 4C: treino, semana-tipo, hábitos, hidratação e acompanhamento passam a ser do motor e dos YAML; a LLM só escreve o resumo, os marcos de força, a alimentação e as notas. Regras novas do treino (§6.6): repetições do substituto pela sua própria posição e nenhum exercício repetido na mesma fase. Semana-tipo: força em 1 / 2 / 3 dias (1 / 2–4 / 5–7 dias por semana), nunca seguidos, a partir da semana-base do V1.
- 30/10/2026 — Verificação dividida em segurança (bloqueia e regenera) e estilo (o motor corrige, ou só regista); promessas de resultados ou de segurança redefinidas; Tai Chi só com `tai_chi` nas preferências (§3 e §8).
- 30/10/2026 — Revisão do plano real (prompt v5): variante contínua do cardio finalizador e marcha «sem acelerar» com «sem intervalos» (§6.3, A CONFIRMAR); promessas de resultado no futuro e «exercícios seguros» (§8); «protege» só como aviso de estilo.
- 31/10/2026 — Telemóvel não recolhido no MVP — lembretes por email; minimização de dados (RGPD) (§10).
- 31/10/2026 — Ortografia (§8): uma palavra desconhecida com uma só forma acentuada no dicionário pt_PT («exercicios» → «exercícios») é corrigida pelo motor; as restantes continuam só como aviso.
- 05/11/2026 — Fase 6B: secção «Depois das 16 semanas» (§5), determinística e sem quinta fase de treino; recomendação da OMS só com idade ≥ 65; textos sem origem nos volumes aprovados na revisão editorial (P1 a P8).
- 05/11/2026 — Fase 7: regras e mensagens do acompanhamento (§9.1, R1 a R17), com limiares marcados «A CONFIRMAR»; margens em R8 e R9 para absorver oscilações de ±0,8 kg; sem destaque da manutenção pela semana.
- 07/11/2026 — Fase 8: regras dos lembretes por email (§9.2): L1 a L4 e os textos do email aprovados pelo José; L5 (suspensão ao fim de 3 períodos sem registo) pedida por ele.
- 17/11/2026 — Fase 10E: dança opcional (§5.1, D1 a D7). Com 1 ou 2 dias por semana, nos dias de caminhada leve; minutos limitados à sessão (`minutos_dia` − 10, mínimo 10); prótese ou cirurgia recente conta como joelhos (qualquer articulação dos membros inferiores); a hipertensão controlada não limita. O prompt fica como está.
- 18/11/2026 — Dias de treino escolhidos pela pessoa (1.J, `dias_treino`) em vez do número de dias; todos os dias equivalentes, sem domingo de descanso; força nunca em dias seguidos (com dois dias seguidos, 1 dia de força); dança em qualquer dia de caminhada leve (§5 e §5.1, D4).
- 18/11/2026 — Fase 10F: Tai Chi opcional (§5.2, T1 a T7), com o mesmo código da dança onde é comum; no PDF, dança e Tai Chi juntos numa secção compacta. O prompt fica como está.
- 29/11/2026 — Ginásio ou piscina (§5.3, G1 a G5), pedido por utilizadores amigos: minutos aeróbios do ginásio dispensam a caminhada diária a partir de 150 por semana; sem força em casa nos dias de musculação; nota de descanso sem dia livre; aviso «sedentário» com 3 dias ou mais. Prompt v8.
- 29/11/2026 — Um só plano ativo por conta (pedido do José): o plano atual é sempre o mais recente; só ele aceita registos novos, retificações e apagamentos de registos, e só ele tem lembretes (L4). Os anteriores ficam em histórico, só para consulta. Se o atual for apagado, o anterior volta a ser o atual.
- 29/11/2026 — R18 (pedido do José): num plano acabado de criar não se pede nem se aceita registo; cada período só se regista a partir do último dia dele (semanal ou a cada 4 semanas), e os períodos terminados sem registo continuam a poder registar-se (registo atrasado).
