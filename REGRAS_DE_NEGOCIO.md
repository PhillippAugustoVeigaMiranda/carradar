# CarRadar — Regras de Negócio v2.0
> Atualizado em 24/06/2026 — Pivô de público-alvo: de revendedor para intermediário ("olheiro").

---

## 1. Definição do Produto

O CarRadar é uma ferramenta de inteligência de mercado para **intermediários de carros usados** — profissionais que garimpam oportunidades em anúncios, negociam com vendedores e oferecem os carros para revendedoras parceiras, ganhando comissão por negócio fechado.

O sistema monitora anúncios na OLX, compara com a tabela FIPE, detecta sinais de golpe automaticamente, analisa fotos com IA e entrega ao cliente apenas oportunidades reais — filtradas, pontuadas e prontas para contato.

**O que o CarRadar NÃO é:**
- Não é sistema de gestão de loja (ERP/CRM) — esse mercado já tem concorrentes consolidados.
- Não é comparador de preços genérico para consumidor final.
- Não substitui a vistoria presencial — filtra e prioriza, o intermediário decide e visita.
- Não é vendido para múltiplos clientes na mesma praça — ver RN-28.

---

## 2. Público-Alvo

**Cliente principal: o intermediário de carros ("olheiro")**

Pessoa física ou MEI que atua como elo entre vendedores particulares e revendedoras. Não compra o carro com capital próprio — apresenta a oportunidade para uma revendedora parceira e recebe comissão quando o negócio fecha.

**Perfil típico:**
- Trabalha de forma autônoma, sem vínculo com nenhuma loja específica.
- Tem rede de 3–10 revendedoras parceiras para quem oferece carros.
- Hoje faz esse trabalho manualmente: vasculha OLX, grupos de WhatsApp, indicações.
- Ganha R$ 1.500–8.000 por carro negociado (2–5% do valor do veículo).
- Precisa de velocidade — quem chega primeiro no vendedor tem a vantagem.
- Não quer que outros olheiros usem a mesma ferramenta na mesma região.

**Por que NÃO é o dono da revendedora:**
- O dono já tem olheiros humanos de confiança.
- Se múltiplas revendedoras usarem o mesmo app e virem a mesma oportunidade, o vendedor recebe várias ligações e sobe o preço — destruindo a oportunidade.
- O dono de loja grande não quer depender de app para busca — quer CRM, estoque, NF-e.

**Segmentos secundários (expansão futura):**
- Compradores pessoa física buscando bom negócio para uso próprio (produto separado, posicionamento diferente).

---

## 3. Proposta de Valor

> "Você encontra carros bons antes de todo mundo, oferece para suas revendedoras parceiras e fecha comissão — sem perder horas vasculhando anúncio falso ou carro batido."

**Por que o intermediário pagaria pelo CarRadar:**
- Ganha R$ 3.000 por carro fechado. Fechar 1 carro a mais por mês já paga o app por 15 meses.
- Hoje gasta 2–4h por dia vasculhando manualmente. O app reduz para 15 minutos de revisão.
- Filtro anti-golpe evita visitas improdutivas (400km para ver uma carcaça).
- Chega antes da concorrência — coletas automáticas de madrugada, relatório já pronto ao acordar.

**Diferenciais frente ao mercado:**
1. Detecção automática de golpe — score de confiabilidade 0–100 antes de qualquer contato.
2. Análise de fotos com IA — descarta carros batidos sem precisar visitar.
3. Comparação FIPE com lógica real de mercado — desconto alto é alerta, não elogio.
4. Deduplicação inteligente — nunca processa o mesmo carro duas vezes.
5. Relatório diário pronto, sem esforço manual.

---

## 4. Regras de Coleta de Dados

**RN-01 — Fonte de dados primária**
A fonte principal é a OLX (olx.com.br). Fontes secundárias (Webmotors, iCarros, Facebook Marketplace) podem ser adicionadas no futuro.

**RN-02 — Frequência de coleta**
Duas coletas automáticas por dia: uma às 06h (cliente acorda com relatório pronto) e uma à meia-noite (captura anúncios novos do dia anterior). Horários configuráveis.

**RN-03 — Escopo da busca**
Cada busca é configurada por: modelo/marca, estado (UF), faixa de preço, faixa de ano e número de páginas. O intermediário define conforme seu mercado de atuação.

**RN-04 — Coleta de imagens**
Coletar até 5 URLs de fotos por anúncio. Necessário para o score de confiabilidade (quantidade de fotos) e para análise de IA.

**RN-05 — Coleta de descrição**
Coletar o texto da descrição do anúncio. Necessário para detecção de expressões típicas de golpe ("em viagem", "entrego em qualquer lugar", etc.).

---

## 5. Regras de Deduplicação (Banco de Dados Inteligente)

**RN-06 — Identificação única**
Cada anúncio é identificado pelo ID único da OLX. Esse ID não muda enquanto o anúncio existe.

**RN-07 — Não-reprocessamento**
Anúncio já no banco com score de confiabilidade calculado e sem mudança de preço → ignorar completamente nas coletas seguintes. Zero custo de IA, zero consulta FIPE.

**RN-08 — Atualização de preço**
Preço mudou em anúncio existente → atualizar preço, recalcular desconto FIPE (gratuito), NÃO refazer análise de foto, emitir alerta se aplicável.

**RN-09 — Tempo de retenção**
Anúncio que não aparece em 7 coletas consecutivas → marcado como inativo (carro vendido ou anúncio removido). Permanece no histórico mas some dos resultados ativos.

**RN-10 — Limpeza periódica**
Anúncios inativos com mais de 90 dias são removidos automaticamente do banco.

---

## 6. Pipeline de Filtragem (do mais barato ao mais caro)

Todo anúncio coletado passa por estas etapas em sequência. Se reprovar em qualquer etapa, é descartado ali — não avança para a próxima.

**ETAPA 1 — Palavras-chave no título (gratuito)**
Descarta: sucata, batido, sinistrado, para peça, leilão, inundado, recuperado, motor fundido, sem motor, bloco, funilaria, lataria, colisão, amassado.

**ETAPA 2 — Filtros de ano, preço e estado (gratuito)**
Descarta anúncios fora da faixa configurada pelo cliente e anúncios de outros estados que a OLX mistura.

**ETAPA 3 — Deduplicação (gratuito)**
Descarta anúncios já processados sem mudança.

**ETAPA 4 — Consulta FIPE (gratuito)**
Obtém preço de referência. Anúncios sem correspondência FIPE seguem sem pontuação de desconto.

**ETAPA 5 — Score de Confiabilidade Anti-Golpe (gratuito)**
Calcula score 0–100 baseado em: razão preço/FIPE, expressões suspeitas na descrição e quantidade de fotos. Score < 50 → PROVÁVEL GOLPE → descartado e salvo no banco para não reprocessar.

**ETAPA 6 — Análise de foto com IA (pago, só para score ≥ 50)**
Envia até 5 fotos ao Claude Vision. Veredito: APROVADO / SUSPEITO / REPROVADO. Carros REPROVADOS são descartados. APROVADOS e SUSPEITOS chegam ao relatório.

---

## 7. Regras do Score de Confiabilidade Anti-Golpe

**RN-11 — Faixas de desconto FIPE com lógica real**
O desconto alto não é bom sinal — é sinal de alerta:
- 0–9% abaixo da FIPE → preço normal
- 10–24% abaixo → faixa segura, desconto legítimo de particular com urgência
- 25–34% abaixo → investigar (-15 pts no score)
- 35–49% abaixo → fora do padrão de mercado (-35 pts)
- 50%+ abaixo → golpe na quase totalidade dos casos (-60 pts)

**RN-12 — Expressões de golpe detectadas no texto**
Lista de ~30 expressões mapeadas: "em viagem", "militar", "entrego em qualquer lugar", "pix antes", etc. Cada expressão detectada: -20 pts (máximo 2 penalizações).

**RN-13 — Quantidade de fotos**
Sem foto: -30 pts | 1 foto: -15 pts | 2 fotos: -5 pts | 4 fotos: +4 pts | 5+ fotos: +8 pts.

**RN-14 — Classificação final**
80–100 → 🟢 CONFIÁVEL | 50–79 → 🟡 SUSPEITO | 0–49 → 🔴 PROVÁVEL GOLPE (descartado).

---

## 8. Regras de Análise de Fotos com IA

**RN-15 — Quando analisar**
Apenas anúncios com score de confiabilidade ≥ 50 e que passaram todas as etapas anteriores.

**RN-16 — Uma análise por anúncio, para sempre**
Análise feita uma única vez e salva no banco. Nunca refeita, mesmo que o anúncio reapareça.

**RN-17 — Mínimo de fotos para análise**
Menos de 2 fotos → veredito automático SUSPEITO sem gastar chamada de IA.

**RN-18 — O que analisar**
Lataria (amassados, repintura irregular, desalinhamento), vidros (trincas, quebrados), interior (bancos rasgados, painel danificado), sinais estruturais de batida (colunas deformadas, solda aparente).

**RN-19 — Justificativa obrigatória**
Todo veredito deve ter explicação em texto: "Amasso visível na porta dianteira esquerda" ou "Lataria em bom estado, sem sinais de dano aparente".

---

## 9. Regras do Relatório e Entrega

**RN-20 — Relatório diário matinal**
O cliente recebe um relatório consolidado todo dia pela manhã com os novos anúncios aprovados. Não recebe notificação por anúncio individual — seria spam.

**RN-21 — Conteúdo por oportunidade**
Para cada carro no relatório: foto principal, título, preço vs FIPE + % desconto, score de confiabilidade, veredito de foto + justificativa, ano, KM, câmbio, cidade, link direto OLX.

**RN-22 — Ordenação**
(1) Score de confiabilidade mais alto, (2) maior desconto FIPE na faixa segura (10–24%), (3) menor KM.

**RN-23 — Alerta imediato de queda de preço**
Carro já no banco da watchlist do cliente com queda de preço → alerta imediato por WhatsApp ou e-mail, fora do ciclo do relatório diário.

---

## 10. Regras do Módulo do Intermediário (NOVO)

Estas regras são específicas para o fluxo de trabalho do olheiro.

**RN-24 — Reserva de oportunidade**
Quando o intermediário decide contatar o vendedor de um carro, ele marca o anúncio como "EM NEGOCIAÇÃO". Isso registra data/hora e impede que ele ofereça o mesmo carro para duas revendedoras ao mesmo tempo sem querer.

**RN-25 — Registro de oferta para revendedora**
Para cada oportunidade, o intermediário registra: qual revendedora foi acionada, em que data, e qual o resultado (aguardando resposta / interessada / recusou / negócio fechado).

**RN-26 — Calculadora de comissão**
Para cada oportunidade, o sistema exibe: "Se fechar a R$ X com Y% de comissão = R$ Z de ganho". Valores de comissão configuráveis pelo cliente (padrão: 3%).

**RN-27 — Histórico de negociações**
O sistema mantém histórico de todos os carros trabalhados, revendedoras acionadas e resultados — para o intermediário acompanhar sua performance e saber quais revendedoras fecham mais.

---

## 11. Regras de Territorialidade e Venda do Produto

**RN-28 — Exclusividade por praça (regra crítica)**
O CarRadar NÃO é vendido para dois intermediários que atuem na mesma cidade/região. Se dois olheiros usam o app e veem a mesma oportunidade, ambos ligam para o mesmo vendedor, o vendedor percebe a demanda e sobe o preço — destruindo o valor do produto para os dois.

**RN-29 — Definição de praça**
Uma praça é definida por raio geográfico ou por município. Ao cadastrar um cliente, o sistema registra sua praça de atuação e bloqueia novos cadastros na mesma área.

**RN-30 — Valor da exclusividade como argumento de venda**
A exclusividade por praça é um diferencial que justifica o preço da assinatura. O cliente sabe que nenhum concorrente direto da região tem acesso às mesmas oportunidades.

---

## 12. Modelo de Negócio e Precificação

O intermediário ganha R$ 1.500–8.000 por carro. Fechar 1 negócio a mais por mês já justifica qualquer plano abaixo.

**Plano Garimpeiro — R$ 147/mês**
- 3 buscas simultâneas (ex: Hilux + Ranger + S10 no PA)
- 2 coletas automáticas por dia
- Score de confiabilidade anti-golpe em todos os anúncios
- Relatório diário por e-mail
- Módulo do intermediário (reserva + registro de oferta + calculadora de comissão)
- Exclusividade na sua praça

**Plano Garimpeiro Pro — R$ 247/mês**
- Tudo do Garimpeiro +
- Buscas em até 3 estados simultaneamente
- Análise de foto com IA (veredito APROVADO/SUSPEITO/REPROVADO)
- Alertas imediatos por WhatsApp quando carro da watchlist cai de preço
- Histórico completo de negociações e performance

**Custo operacional estimado por cliente/mês (Plano Pro):**
- IA (score + análise de foto): ~R$ 5–20
- Infraestrutura: ~R$ 10–20
- **Margem bruta estimada: R$ 200–230 por cliente**

---

## 13. Pontos em Aberto para Debate

1. **Consulta de placa/histórico de sinistro:** Integrar serviço pago (TrakCar, CarcheckBrasil) para anúncios com alto desconto aprovados pelo score? Custo ~R$ 5–15 por consulta. Poderia ser cobrado separadamente ao cliente ("consultar placa por R$ 5").

2. **KM suspeito:** Carro com KM muito baixo para o ano (2018 com 8.000 km) pode ser adulteração de odômetro — sinalizar automaticamente no score?

3. **Score de liquidez por modelo e região:** Hilux tem liquidez altíssima em todo o Brasil. Gol vende rápido no interior. Vale cruzar com dados de demanda regional para pontuar oportunidades com maior giro?

4. **Como definir o raio de exclusividade por praça:** Por município? Por raio de X km? Por microrregião IBGE? Essa definição impacta diretamente quantos clientes podemos ter por estado.

5. **Período de teste:** 7 dias grátis para o intermediário validar se o produto funciona na praça dele antes de assinar?

6. **Notificação imediata vs. relatório diário:** Para oportunidades com score muito alto (ex: 90+, desconto 20%, foto aprovada), notificar na hora em vez de esperar o relatório da manhã?

---

*Documento v2.0 — Pivô validado em conversa com revendedora real (prima do Phillipp)*
*Próximo passo: debater os 6 pontos em aberto e então implementar o Módulo do Intermediário (RN-24 a RN-27)*
