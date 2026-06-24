"""
=============================================================================
app.py — CarRadar
=============================================================================
Interface web do cliente usando Streamlit.

O QUE É STREAMLIT?
  Streamlit transforma scripts Python em aplicações web interativas.
  Sem precisar de HTML, CSS ou JavaScript — tudo em Python.
  Ideal para dashboards de dados, ferramentas internas e protótipos.

COMO RODAR:
  pip install streamlit
  streamlit run app.py

  Abre automaticamente em: http://localhost:8501

PÁGINAS DA APLICAÇÃO:
  🔍 Buscar Carros    → executa o agente e mostra resultados em tempo real
  📋 Minha Watchlist  → gerencia os anúncios monitorados
  📊 Dashboard        → estatísticas e gráficos de evolução de preço
  ⚙️  Configurações   → parâmetros de busca e alertas

CONCEITOS STREAMLIT USADOS:
  st.sidebar          → menu lateral
  st.dataframe()      → tabela interativa
  st.metric()         → cartão de métrica (número grande)
  st.columns()        → layout em colunas
  st.expander()       → seção expansível
  st.form()           → formulário com botão de submit
  st.spinner()        → indicador de carregamento
  st.success/warning  → mensagens coloridas
  st.plotly_chart()   → gráficos interativos
  @st.cache_data      → cache para não recarregar dados a cada interação
=============================================================================
"""

import io
import sys
import json
import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from datetime import datetime

from database import Database
from agent import CarRadarAgent
import intermediario as inter


# ── Configuração da página ────────────────────────────────────────────────────
# Deve ser a primeira chamada Streamlit no arquivo
st.set_page_config(
    page_title="CarRadar",
    page_icon="🚗",
    layout="wide",           # usa toda a largura da tela
    initial_sidebar_state="expanded",
)

# ── CSS customizado ───────────────────────────────────────────────────────────
st.markdown("""
<style>
    /* Card de anúncio */
    .anuncio-card {
        background: white;
        border: 1px solid #dee2e6;
        border-radius: 8px;
        padding: 15px;
        margin-bottom: 10px;
        box-shadow: 0 2px 4px rgba(0,0,0,0.05);
    }
    /* Badge de classificação */
    .badge-otimo    { background: #28a745; color: white; padding: 3px 8px; border-radius: 12px; font-size: 12px; }
    .badge-bom      { background: #17a2b8; color: white; padding: 3px 8px; border-radius: 12px; font-size: 12px; }
    .badge-justo    { background: #6c757d; color: white; padding: 3px 8px; border-radius: 12px; font-size: 12px; }
    .badge-acima    { background: #dc3545; color: white; padding: 3px 8px; border-radius: 12px; font-size: 12px; }
    /* Cabeçalho */
    .header-bar {
        background: linear-gradient(135deg, #1a1a2e 0%, #16213e 100%);
        color: white;
        padding: 20px;
        border-radius: 8px;
        margin-bottom: 20px;
    }
</style>
""", unsafe_allow_html=True)


# ── Inicialização do banco ────────────────────────────────────────────────────
@st.cache_resource
def get_db() -> Database:
    """
    Retorna a conexão com o banco de dados.

    @st.cache_resource garante que uma única conexão é reutilizada
    em todas as interações do usuário (sem abrir/fechar a cada clique).
    """
    return Database()


db = get_db()

# Limpa anuncios nao salvos com mais de 24h a cada inicializacao
try:
    db.limpar_anuncios_antigos(horas=24)
except AttributeError:
    pass  # banco antigo ainda em cache — reinicie o Streamlit


# ── Funções auxiliares ────────────────────────────────────────────────────────

def formatar_preco(valor: int) -> str:
    """Formata inteiro como moeda brasileira."""
    return f"R$ {valor:,.0f}".replace(",", ".")


def badge_desconto(desconto: float) -> str:
    """Retorna HTML do badge colorido baseado no desconto FIPE."""
    if desconto >= 20:
        return f'<span class="badge-otimo">🔥 {desconto:.0f}% abaixo FIPE</span>'
    elif desconto >= 10:
        return f'<span class="badge-bom">✅ {desconto:.0f}% abaixo FIPE</span>'
    elif desconto >= 0:
        return f'<span class="badge-justo">⚖️ preço justo</span>'
    else:
        return f'<span class="badge-acima">⬆️ {abs(desconto):.0f}% acima FIPE</span>'


def cor_recomendacao(rec: str) -> str:
    """Retorna emoji + texto colorido para a recomendação da IA."""
    cores = {
        "COMPRAR":    "🟢 COMPRAR",
        "INVESTIGAR": "🟡 INVESTIGAR",
        "IGNORAR":    "🔴 IGNORAR",
    }
    return cores.get(rec, rec)


def badge_confiabilidade(classificacao: str, score: int) -> str:
    """Retorna HTML do badge de confiabilidade do anuncio."""
    estilos = {
        "CONFIAVEL":      "background:#28a745;color:white",
        "SUSPEITO":       "background:#ffc107;color:#333",
        "PROVAVEL GOLPE": "background:#dc3545;color:white",
    }
    emojis = {
        "CONFIAVEL":      "🟢",
        "SUSPEITO":       "🟡",
        "PROVAVEL GOLPE": "🔴",
    }
    labels = {
        "CONFIAVEL":      "CONFIAVEL",
        "SUSPEITO":       "SUSPEITO",
        "PROVAVEL GOLPE": "PROVAVEL GOLPE",
    }
    estilo = estilos.get(classificacao, "background:#6c757d;color:white")
    emoji  = emojis.get(classificacao, "⚪")
    label  = labels.get(classificacao, classificacao)
    return (
        f'<span style="{estilo};padding:3px 8px;border-radius:12px;'
        f'font-size:12px;font-weight:bold">'
        f'{emoji} {label} ({score}/100)</span>'
    )


# =========================================================================
# BARRA LATERAL (Navegação)
# =========================================================================
with st.sidebar:
    st.markdown("## 🚗 CarRadar")
    st.markdown("*Monitor de carros usados*")
    st.divider()

    pagina = st.radio(
        "Navegação",
        ["🔍 Buscar Carros", "📋 Watchlist", "🤝 Negociações", "📊 Dashboard", "⚙️ Configurações"],
        label_visibility="hidden",
    )

    st.divider()

    # Estatísticas rápidas na sidebar
    stats = db.estatisticas()
    st.metric("Anúncios no banco", stats["total_anuncios"])
    st.metric("Na watchlist", stats["watchlist"])
    st.metric("Alertas hoje", stats["alertas_hoje"])


# =========================================================================
# PÁGINA 1: BUSCAR CARROS
# =========================================================================
if pagina == "🔍 Buscar Carros":

    st.markdown("## 🔍 Buscar Carros na OLX")

    # Formulário de busca
    with st.form("form_busca"):
        col1, col2, col3 = st.columns(3)

        with col1:
            busca = st.text_input(
                "Carro",
                placeholder="Ex: civic, gol, hilux",
                help="Marca + modelo ou só o modelo"
            )

        with col2:
            estado = st.selectbox(
                "Estado",
                ["pa", "sp", "rj", "mg", "ba", "am", "ce", "go", "pe", "pr", "rs", "sc", "df"],
                format_func=str.upper,
            )

        with col3:
            preco_max = st.number_input(
                "Preço máximo (R$)",
                min_value=0,
                max_value=500000,
                value=80000,
                step=5000,
            )

        col4, col5, col6, col7 = st.columns(4)
        with col4:
            max_paginas = st.slider("Páginas OLX", 1, 5, 2,
                                    help="Cada página tem ~30 anúncios")
        with col5:
            usar_fipe = st.checkbox("Consultar FIPE", value=True,
                                    help="Compara com tabela de referência (gratuito)")
        with col6:
            ano_min = st.number_input("Ano mínimo", min_value=1990, max_value=2026,
                                      value=2010, step=1)
        with col7:
            ano_max = st.number_input("Ano máximo", min_value=1990, max_value=2026,
                                      value=2026, step=1)

        # IA removida da busca geral — agora fica na Watchlist por demanda
        usar_ia = False

        buscar = st.form_submit_button("🔍 Buscar", use_container_width=True, type="primary")

    # Execução da busca
    if buscar and busca:
        log_buffer = io.StringIO()
        with st.spinner(f"Buscando '{busca}' na OLX..."):
            agent = CarRadarAgent()
            old_stdout = sys.stdout
            sys.stdout = log_buffer
            try:
                resultados = agent.buscar_e_analisar(
                    busca=busca,
                    estado=estado,
                    preco_max=preco_max,
                    max_paginas=max_paginas,
                    usar_fipe=usar_fipe,
                    usar_ia=usar_ia,
                    ano_min=ano_min,
                    ano_max=ano_max,
                )
            finally:
                sys.stdout = old_stdout

        stats = getattr(agent, "stats", {})
        # Guarda o busca_id desta busca para filtrar a display abaixo
        if stats.get("busca_id"):
            st.session_state["busca_id_atual"] = stats["busca_id"]
            st.session_state["busca_label"] = f"{busca.title()} / {estado.upper() if estado else 'Todos'}"

        if resultados:
            st.success(f"✅ {len(resultados)} novos anúncios encontrados!")
        else:
            # Explica exatamente o que aconteceu
            coletados = stats.get("coletados", 0)
            if coletados == 0:
                st.warning("⚠️ A OLX não retornou resultados para essa busca. Tente outros termos ou remova filtros de preço.")
            else:
                linhas = [f"🔍 **{coletados} anúncios** encontrados na OLX, mas nenhum passou pelos filtros:"]
                rq = stats.get("removidos_qualidade", 0)
                rr = stats.get("removidos_revendedora", 0)
                re_ = stats.get("removidos_estado", 0)
                ra = stats.get("removidos_ano", 0)
                rg = stats.get("removidos_golpe", 0)
                dup = stats.get("duplicados", 0)
                if rq:
                    linhas.append(f"- **{rq} removidos** por qualidade (sucata, batido, para peças)")
                if rr:
                    linhas.append(f"- **{rr} removidos** por tipo de vendedor (lojas/revendedoras — não são particulares)")
                if rg:
                    linhas.append(f"- **{rg} removidos** como provável golpe (score de confiabilidade < 50)")
                if re_:
                    estados_rej = stats.get("estados_rejeitados", {})
                    if estados_rej:
                        top = sorted(estados_rej.items(), key=lambda x: -x[1])[:5]
                        dist = ", ".join(f"{s}({n})" for s, n in top)
                        linhas.append(f"- **{re_} removidos** por estado — carros são de: {dist}")
                    else:
                        linhas.append(f"- **{re_} removidos** por estado — OLX mistura resultados de outros estados")
                    linhas.append(f"  💡 **Sugestão:** esse modelo pode ser raro em {stats.get('estado_buscado','PA')}. Tente buscar sem filtro de estado ou selecione \"Todos\".")
                if ra:
                    ano_min_b = stats.get("ano_min_buscado", 0)
                    ano_max_b = stats.get("ano_max_buscado", 9999)
                    preco_max_b = stats.get("preco_max_buscado", 0)
                    linhas.append(f"- **{ra} removidos** por ano — todos os anúncios têm ano fora de {ano_min_b}–{ano_max_b}")
                    if ano_min_b > 2015:
                        linhas.append(f"  💡 **Sugestão:** reduza o ano mínimo para {ano_min_b - 3} ou aumente o preço máximo acima de R$ {preco_max_b:,.0f}")
                if dup:
                    linhas.append(f"- **{dup} duplicados** — já estavam no banco de dados")
                st.info("\n".join(linhas))

        with st.expander("Ver log da busca"):
            st.code(log_buffer.getvalue() or "(sem output)", language=None)

    # Exibe anúncios do banco (sempre, não só após busca)
    st.divider()

    busca_id_atual = st.session_state.get("busca_id_atual")
    busca_label = st.session_state.get("busca_label", "")

    col_title, col_toggle = st.columns([3, 1])
    with col_title:
        if busca_id_atual and busca_label:
            st.markdown(f"### Resultados: {busca_label}")
        else:
            st.markdown("### Anuncios Disponiveis")
    with col_toggle:
        ver_historico = st.toggle("Ver historico (24h)", value=False,
                                  help="Mostra anuncios de todas as buscas das ultimas 24h")

    # Filtros rápidos
    filtro_texto = st.text_input("Buscar nos resultados", placeholder="Ex: gol, civic, hilux...")

    col_f1, col_f2, col_f3, col_f4 = st.columns(4)
    with col_f1:
        filtro_estado = st.selectbox(
            "Filtrar por estado",
            ["Todos", "PA", "SP", "RJ", "MG", "BA", "AM"],
        )
    with col_f2:
        filtro_desconto = st.slider("Desconto FIPE minimo (%)", 0, 50, 0)
    with col_f3:
        filtro_recomendacao = st.multiselect(
            "Recomendacao IA",
            ["COMPRAR", "INVESTIGAR", "IGNORAR"],
            default=["COMPRAR", "INVESTIGAR"],
        )
    with col_f4:
        filtro_confiabilidade = st.multiselect(
            "Confiabilidade",
            ["CONFIAVEL", "SUSPEITO", "PROVAVEL GOLPE"],
            default=["CONFIAVEL", "SUSPEITO"],
            help="Filtra pelo score de risco de golpe detectado automaticamente",
        )

    # Busca anúncios com filtros
    # Se tem busca atual e nao esta em modo historico, filtra pelo busca_id
    filtro_busca_id = None if ver_historico else busca_id_atual
    try:
        anuncios = db.buscar_anuncios(
            estado=filtro_estado if filtro_estado != "Todos" else None,
            desconto_min=filtro_desconto,
            busca_id=filtro_busca_id,
            limite=100,
        )
    except TypeError:
        # Banco em cache sem suporte a busca_id — reinicie o Streamlit
        anuncios = db.buscar_anuncios(
            estado=filtro_estado if filtro_estado != "Todos" else None,
            desconto_min=filtro_desconto,
            limite=100,
        )
        st.warning("Reinicie o Streamlit (Ctrl+C e streamlit run app.py) para ativar o filtro por busca."
        )

    # Filtra por texto livre no titulo
    if filtro_texto:
        termo = filtro_texto.lower()
        anuncios = [a for a in anuncios if termo in a.get("titulo", "").lower()]

    # Filtra por recomendacao IA
    if filtro_recomendacao:
        anuncios = [
            a for a in anuncios
            if (a.get("ia_recomendacao") or "INVESTIGAR") in filtro_recomendacao
        ]

    # Filtra por confiabilidade (anti-golpe)
    if filtro_confiabilidade:
        anuncios = [
            a for a in anuncios
            if (a.get("fraude_classificacao") or "CONFIAVEL") in filtro_confiabilidade
        ]

    # Ordena por desconto FIPE (maiores descontos primeiro)
    anuncios.sort(key=lambda x: x.get("desconto_fipe", 0), reverse=True)

    if not anuncios:
        if not busca_id_atual:
            st.info("Nenhuma busca realizada ainda. Use o formulario acima para buscar carros.")
        elif ver_historico:
            st.info("Nenhum anuncio no historico das ultimas 24h.")
        else:
            st.info("Nenhum anuncio nesta busca passou pelos filtros. Tente ajustar os filtros ou faca uma nova busca.")
    else:
        st.caption(f"{len(anuncios)} anuncios encontrados — ordenados por maior desconto FIPE (carros acima da FIPE aparecem no final)")

        # Exibe cada anúncio como um card
        for a in anuncios:
            with st.container():
                col_img, col_info, col_acoes = st.columns([1, 4, 1])

                with col_img:
                    foto = a.get("foto", "")
                    if foto and str(foto).startswith("http"):
                        # Usa HTML direto — st.image() falha com URLs da OLX (bloqueio server-side)
                        st.markdown(
                            f'<img src="{foto}" width="120" style="border-radius:6px;object-fit:cover">',
                            unsafe_allow_html=True,
                        )
                    else:
                        st.markdown("🚗")

                with col_info:
                    desconto = a.get("desconto_fipe", 0)
                    badge = ""
                    if desconto >= 30:
                        badge = " 🔥 **OFERTA IMPERDÍVEL**"
                    elif desconto >= 15:
                        badge = " ✅ **BOM NEGÓCIO**"
                    elif desconto < 0:
                        badge = " ⬆️ **ACIMA DA FIPE**"
                    st.markdown(f"**{a['titulo']}**{badge}")

                    col_p1, col_p2, col_p3 = st.columns(3)
                    col_p1.metric("Preço", formatar_preco(a["preco"]))
                    col_p2.metric("FIPE", a.get("preco_fipe_exib", "--"))
                    if desconto > 0:
                        col_p3.metric("Desconto FIPE", f"{desconto:.0f}% abaixo")
                    elif desconto < 0:
                        col_p3.metric("Desconto FIPE", f"{abs(desconto):.0f}% acima")
                    else:
                        col_p3.metric("Desconto FIPE", "0%")

                    # Linha de detalhes
                    detalhes = []
                    if a.get("ano"):    detalhes.append(f"📅 {a['ano']}")
                    if a.get("km"):     detalhes.append(f"🛣️ {a['km']}")
                    if a.get("cambio"): detalhes.append(f"⚙️ {a['cambio']}")
                    if a.get("cidade"): detalhes.append(f"📍 {a['cidade']}/{a.get('estado','')}")
                    st.caption(" | ".join(detalhes))

                    # Badge de confiabilidade (anti-golpe)
                    fraude_class = a.get("fraude_classificacao")
                    fraude_score = a.get("fraude_score")
                    if fraude_class and fraude_score is not None:
                        st.markdown(
                            badge_confiabilidade(fraude_class, fraude_score),
                            unsafe_allow_html=True,
                        )
                        # Mostra sinais negativos detectados (se houver)
                        import json as _json
                        sinais_raw = a.get("fraude_sinais")
                        if sinais_raw and isinstance(sinais_raw, str):
                            try:
                                sinais = _json.loads(sinais_raw)
                                negativos = [s["sinal"] for s in sinais if s.get("peso", 0) < 0]
                                if negativos and fraude_class != "CONFIÁVEL":
                                    with st.expander("⚠️ Ver sinais de alerta"):
                                        for s in negativos:
                                            st.caption(f"• {s}")
                            except Exception:
                                pass

                    # Badges e recomendação IA
                    if a.get("ia_recomendacao"):
                        st.caption(
                            f"{cor_recomendacao(a['ia_recomendacao'])} — "
                            f"{a.get('ia_justificativa', '')}"
                        )

                with col_acoes:
                    st.link_button("Ver OLX", a["url"], use_container_width=True)

                    # Botão watchlist
                    watchlist_atual = db.listar_watchlist()
                    ids_watchlist = {w["id"] for w in watchlist_atual}

                    if a["id"] not in ids_watchlist:
                        if st.button("⭐ Watch", key=f"w_{a['id']}", use_container_width=True):
                            db.adicionar_watchlist(a["id"])
                            st.rerun()
                    else:
                        if st.button("✅ Na lista", key=f"w_{a['id']}", use_container_width=True):
                            db.remover_watchlist(a["id"])
                            st.rerun()

                st.divider()


# =========================================================================
# PÁGINA 2: WATCHLIST
# =========================================================================
elif pagina == "📋 Watchlist":

    st.markdown("## ⭐ Minha Watchlist")
    st.caption("Anúncios que você está monitorando. Você receberá alerta quando o preço cair.")

    watchlist = db.listar_watchlist()

    if not watchlist:
        st.info("Sua watchlist está vazia. Adicione anúncios na página 'Buscar Carros'.")
    else:
        # ── Botão global: Analisar TODA a watchlist com IA ───────────────────
        n_wl = len(watchlist)
        custo_estimado = n_wl * 0.002  # ~R$ 0,002 por anúncio (Claude Haiku)
        st.info(
            f"💡 Você tem **{n_wl} carro(s)** na watchlist. "
            f"A análise IA custa ~**R$ {custo_estimado:.2f}** no total "
            f"(R$ 0,002 por carro)."
        )

        col_ia1, col_ia2 = st.columns([2, 1])
        with col_ia1:
            analisar_todos = st.button(
                f"🤖 Analisar watchlist com IA (R$ {custo_estimado:.2f})",
                use_container_width=True,
                help="O Claude analisa cada carro e dá score e recomendação de compra"
            )
        with col_ia2:
            st.caption("Gratuito: coleta + FIPE\nPago: análise IA por demanda")

        # Confirmação antes de executar
        if analisar_todos:
            st.warning(
                f"⚠️ **Confirmar análise IA?**\n\n"
                f"Serão analisados **{n_wl} carro(s)** com custo estimado de "
                f"**R$ {custo_estimado:.2f}**.\n\n"
                f"Este valor será descontado do seu crédito na API Anthropic."
            )
            col_conf, col_canc = st.columns(2)
            with col_conf:
                if st.button("✅ Confirmar e analisar", type="primary", use_container_width=True):
                    from agent import analisar_anuncio_com_ia
                    import json
                    progresso = st.progress(0)
                    for i, item in enumerate(watchlist):
                        with st.spinner(f"Analisando {item['titulo'][:40]}..."):
                            analise = analisar_anuncio_com_ia(item)
                            db.conn.execute("""
                                UPDATE anuncios SET
                                    ia_score=?, ia_recomendacao=?, ia_justificativa=?,
                                    ia_alertas=?, ia_positivos=?
                                WHERE id=?
                            """, (
                                analise.get("score", 5),
                                analise.get("recomendacao", "INVESTIGAR"),
                                analise.get("justificativa", ""),
                                json.dumps(analise.get("alertas", []), ensure_ascii=False),
                                json.dumps(analise.get("pontos_positivos", []), ensure_ascii=False),
                                item["id"],
                            ))
                            db.conn.commit()
                        progresso.progress((i + 1) / n_wl)
                    st.success(f"✅ {n_wl} carros analisados! Recarregando...")
                    st.rerun()
            with col_canc:
                if st.button("❌ Cancelar", use_container_width=True):
                    st.rerun()

        st.divider()

        # ── Cards individuais da watchlist ────────────────────────────────────
        for item in watchlist:
            with st.expander(
                f"🚗 {item['titulo']} — {formatar_preco(item['preco'])}",
                expanded=True
            ):
                col1, col2, col3 = st.columns(3)
                col1.metric("Preço atual", formatar_preco(item["preco"]))
                col2.metric("Preço FIPE", item.get("preco_fipe_exib", "N/A"))
                col3.metric("Desconto", f"{item.get('desconto_fipe', 0):.0f}%")

                # Resultado IA (se já foi analisado)
                if item.get("ia_recomendacao"):
                    rec = item["ia_recomendacao"]
                    score = item.get("ia_score", "?")
                    just = item.get("ia_justificativa", "")
                    cor = {"COMPRAR": "🟢", "INVESTIGAR": "🟡", "IGNORAR": "🔴"}.get(rec, "⚪")
                    st.success(f"🤖 IA: {cor} **{rec}** (Score {score}/10) — {just}")

                # Nota e preço alvo
                col_nota, col_alvo = st.columns(2)
                with col_nota:
                    nota = st.text_input(
                        "Sua nota",
                        value=item.get("nota", ""),
                        key=f"nota_{item['id']}",
                        placeholder="Ex: ver primeiro e depois decidir"
                    )
                with col_alvo:
                    preco_alvo = st.number_input(
                        "Alertar se preço chegar em (R$)",
                        min_value=0,
                        value=item.get("preco_alvo", 0),
                        step=1000,
                        key=f"alvo_{item['id']}",
                        help="Deixe 0 para alertar em qualquer queda"
                    )

                col_save, col_remove, col_link = st.columns(3)
                with col_save:
                    if st.button("💾 Salvar", key=f"save_{item['id']}", use_container_width=True):
                        db.atualizar_preco_alvo(item["id"], preco_alvo)
                        st.success("Salvo!")
                with col_remove:
                    if st.button("🗑️ Remover", key=f"rem_{item['id']}", use_container_width=True):
                        db.remover_watchlist(item["id"])
                        st.rerun()
                with col_link:
                    st.link_button("Ver OLX", item["url"], use_container_width=True)

                # Gráfico histórico de preço
                historico = db.historico_de_preco(item["id"])
                if len(historico) >= 2:
                    df_hist = pd.DataFrame(historico)
                    df_hist["registrado_em"] = pd.to_datetime(df_hist["registrado_em"])
                    fig = px.line(
                        df_hist,
                        x="registrado_em",
                        y="preco",
                        title="Histórico de Preço",
                        labels={"preco": "Preço (R$)", "registrado_em": "Data"},
                    )
                    fig.update_yaxes(tickprefix="R$ ", tickformat=",")
                    st.plotly_chart(fig, use_container_width=True)
                else:
                    st.caption("📊 Histórico disponível após 2+ coletas do mesmo anúncio")


# =========================================================================
# PÁGINA 3: NEGOCIAÇÕES
# =========================================================================
elif pagina == "🤝 Negociações":

    st.markdown("## 🤝 Módulo do Intermediário")
    st.caption("Gerencie oportunidades, revendedoras parceiras e acompanhe sua performance.")

    aba = st.tabs(["📋 Oportunidades", "🔄 Em Negociação", "📈 Performance", "🏢 Revendedoras"])

    # ── ABA 1: Oportunidades disponíveis ────────────────────────────────────
    with aba[0]:
        st.markdown("### Oportunidades disponíveis para negociar")
        st.caption("Anúncios aprovados que ainda não foram iniciados como negociação.")

        # Busca anúncios com score aprovado
        todos_anuncios = db.buscar_anuncios(limite=200)
        aprovados = [
            a for a in todos_anuncios
            if (a.get("fraude_score") or 0) >= 50
        ]

        # Remove os que já têm negociação iniciada
        negs_ativas = inter.listar_negociacoes_ativas(db)
        ids_em_neg = {n["anuncio_id"] for n in negs_ativas}

        historico = inter.listar_historico_negociacoes(db, limite=500)
        ids_historico = {n["anuncio_id"] for n in historico}

        disponiveis = [
            a for a in aprovados
            if a["id"] not in ids_em_neg and a["id"] not in ids_historico
        ]

        if not disponiveis:
            st.info("Nenhuma oportunidade nova disponível. Faça uma busca na página 'Buscar Carros'.")
        else:
            st.caption(f"**{len(disponiveis)} oportunidade(s)** prontas para iniciar negociação")

            for a in disponiveis:
                with st.container():
                    col_info, col_score, col_btn = st.columns([4, 2, 1])

                    with col_info:
                        desconto = a.get("desconto_fipe", 0)
                        flag = " 🔥" if desconto >= 20 else (" ✅" if desconto >= 10 else "")
                        st.markdown(f"**{a['titulo']}**{flag}")
                        detalhes = []
                        if a.get("ano"):    detalhes.append(f"📅 {a['ano']}")
                        if a.get("km"):     detalhes.append(f"🛣️ {a['km']}")
                        if a.get("cidade"): detalhes.append(f"📍 {a['cidade']}/{a.get('estado','')}")
                        st.caption(" | ".join(detalhes))

                        col_p1, col_p2, col_p3 = st.columns(3)
                        col_p1.metric("Preço", formatar_preco(a["preco"]))
                        col_p2.metric("FIPE", a.get("preco_fipe_exib", "--"))
                        col_p3.metric("Desconto", f"{desconto:.0f}%")

                    with col_score:
                        fs = a.get("fraude_score", 0)
                        fc = a.get("fraude_classificacao", "")
                        if fc:
                            st.markdown(
                                badge_confiabilidade(fc, fs),
                                unsafe_allow_html=True,
                            )
                        # Calculadora de comissão rápida
                        comissao = inter.calcular_comissao(a["preco"], 3.0)
                        st.caption(f"💰 Comissão estimada (3%): **{formatar_preco(comissao['valor'])}**")

                    with col_btn:
                        st.link_button("Ver OLX", a["url"], use_container_width=True)
                        if st.button("🤝 Negociar", key=f"neg_{a['id']}", use_container_width=True, type="primary"):
                            inter.iniciar_negociacao(db, a["id"])
                            st.success("Negociação iniciada!")
                            st.rerun()

                    st.divider()


    with aba[1]:
        st.markdown("### Negociacoes em andamento")

        negs = inter.listar_negociacoes_ativas(db)
        revendedoras = inter.listar_revendedoras(db)

        if not negs:
            st.info("Nenhuma negociacao ativa. Inicie uma na aba Oportunidades.")
        else:
            st.caption(f"**{len(negs)} negociacao(oes)** em andamento")

            for neg in negs:
                titulo = neg.get("titulo", neg["anuncio_id"])
                preco = neg.get("preco", 0)
                status_label = inter.STATUS_NEGOCIACAO.get(neg["status"], neg["status"])

                with st.expander(f"[negociando] {titulo} -- {formatar_preco(preco)} | {status_label}", expanded=True):
                    col_d, col_s = st.columns([3, 1])
                    with col_d:
                        detalhes = []
                        if neg.get("ano"):    detalhes.append(f"Ano {neg['ano']}")
                        if neg.get("km"):     detalhes.append(f"KM: {neg['km']}")
                        if neg.get("cidade"): detalhes.append(f"Local: {neg['cidade']}/{neg.get('estado','')}")
                        if detalhes:
                            st.caption(" | ".join(detalhes))
                        col_p1, col_p2 = st.columns(2)
                        fipe_val = neg.get("preco_fipe", 0)
                        col_p1.metric("FIPE", formatar_preco(fipe_val) if fipe_val else "--")
                        col_p2.metric("Desconto", f"{neg.get('desconto_fipe', 0):.0f}%")
                        st.caption(f"Iniciada em: {neg['iniciada_em'][:10]}")
                        if neg.get("observacao"):
                            st.caption(f"Obs: {neg['observacao']}")
                    with col_s:
                        st.link_button("Ver OLX", neg.get("url", "#"), use_container_width=True)
                        if st.button("Desistir", key=f"des_{neg['anuncio_id']}", use_container_width=True):
                            inter.atualizar_status_negociacao(db, neg["anuncio_id"], "DESISTIU")
                            st.rerun()

                    ofertas = inter.listar_ofertas_do_anuncio(db, neg["anuncio_id"])
                    if ofertas:
                        st.markdown("**Ofertas registradas:**")
                        for oferta in ofertas:
                            resultado = inter.RESULTADO_OFERTA.get(oferta["resultado"], oferta["resultado"])
                            st.caption(
                                f"* **{oferta['revendedora_nome']}** ({oferta['revendedora_cidade']}) -- "
                                f"{oferta['comissao_pct']}% -- Comissao: {formatar_preco(oferta['valor_comissao_estimado'])} -- "
                                f"Status: {resultado}"
                            )
                            if oferta["resultado"] == "AGUARDANDO":
                                col_ac, col_rec = st.columns(2)
                                with col_ac:
                                    if st.button("Fechou!", key=f"fecha_{oferta['id']}", use_container_width=True, type="primary"):
                                        inter.atualizar_resultado_oferta(db, oferta["id"], "FECHADO", oferta["valor_comissao_estimado"])
                                        st.success("Negocio fechado!")
                                        st.rerun()
                                with col_rec:
                                    if st.button("Recusou", key=f"rec_{oferta['id']}", use_container_width=True):
                                        inter.atualizar_resultado_oferta(db, oferta["id"], "RECUSOU")
                                        st.rerun()

                    if revendedoras:
                        st.markdown("**Registrar oferta para revendedora:**")
                        with st.form(f"oferta_{neg['anuncio_id']}"):
                            col_rev, col_com, col_obs = st.columns([2, 1, 2])
                            with col_rev:
                                opcoes_rev = {r["id"]: f"{r['nome']} ({r['cidade']})" for r in revendedoras}
                                rev_id = st.selectbox(
                                    "Revendedora",
                                    options=list(opcoes_rev.keys()),
                                    format_func=lambda x: opcoes_rev[x],
                                    key=f"sel_rev_{neg['anuncio_id']}",
                                )
                            with col_com:
                                com_pct = st.number_input(
                                    "Comissao (%)",
                                    min_value=0.5, max_value=10.0, value=3.0, step=0.5,
                                    key=f"com_{neg['anuncio_id']}",
                                )
                                com_valor = inter.calcular_comissao(preco, com_pct)
                                st.caption(f"= {formatar_preco(com_valor['valor'])}")
                            with col_obs:
                                obs_oferta = st.text_input(
                                    "Observacao",
                                    placeholder="Ex: enviou WhatsApp",
                                    key=f"obs_{neg['anuncio_id']}",
                                )
                            if st.form_submit_button("Registrar oferta", use_container_width=True, type="primary"):
                                inter.registrar_oferta(db, neg["anuncio_id"], rev_id, com_pct, obs_oferta)
                                st.success("Oferta registrada!")
                                st.rerun()
                    else:
                        st.warning("Cadastre ao menos uma revendedora na aba Revendedoras.")

    with aba[2]:
        st.markdown("### Sua performance")

        stats_inter = inter.estatisticas_intermediario(db)

        col1, col2, col3, col4 = st.columns(4)
        col1.metric("Total negociacoes", stats_inter["total_negociacoes"])
        col2.metric("Fechados", stats_inter["negociacoes_fechadas"])
        col3.metric("Conversao", f"{stats_inter['taxa_conversao_pct']}%")
        col4.metric("Comissao total", formatar_preco(stats_inter["comissao_total"]))

        if stats_inter["negociacoes_fechadas"] > 0:
            st.metric("Comissao media por negocio", formatar_preco(stats_inter["comissao_media"]))

        st.divider()
        st.markdown("### Historico")
        historico_neg = inter.listar_historico_negociacoes(db, limite=50)

        if not historico_neg:
            st.info("Nenhuma negociacao registrada ainda.")
        else:
            for neg in historico_neg:
                status = inter.STATUS_NEGOCIACAO.get(neg["status"], neg["status"])
                icone = {"FECHADO": "[OK]", "DESISTIU": "[X]", "EM_NEGOCIACAO": "[...]", "OFERTA_ENVIADA": "[->]"}.get(neg["status"], "[?]")
                with st.expander(f"{icone} {neg.get('titulo', neg['anuncio_id'])} -- {status}"):
                    col1, col2 = st.columns(2)
                    col1.metric("Preco", formatar_preco(neg.get("preco", 0)))
                    col2.metric("Desconto FIPE", f"{neg.get('desconto_fipe', 0):.0f}%")
                    st.caption(f"Iniciada: {neg['iniciada_em'][:10]} | Atualizada: {neg['atualizada_em'][:10]}")
                    ofertas_h = inter.listar_ofertas_do_anuncio(db, neg["anuncio_id"])
                    for of in ofertas_h:
                        resultado = inter.RESULTADO_OFERTA.get(of["resultado"], of["resultado"])
                        valor_real = of.get("valor_comissao_real", 0)
                        extra = f" -- Comissao: **{formatar_preco(valor_real)}**" if of["resultado"] == "FECHADO" else ""
                        st.caption(f"* {of['revendedora_nome']} -- {resultado}{extra}")

    with aba[3]:
        st.markdown("### Revendedoras parceiras")

        revendedoras = inter.listar_revendedoras(db)

        with st.form("form_revendedora"):
            st.markdown("**Cadastrar nova revendedora:**")
            col_n, col_c, col_t = st.columns(3)
            with col_n:
                rev_nome = st.text_input("Nome", placeholder="Ex: Auto Silva")
            with col_c:
                rev_cidade = st.text_input("Cidade", placeholder="Ex: Belem")
            with col_t:
                rev_contato = st.text_input("Contato", placeholder="Ex: (91) 99999-0001")
            if st.form_submit_button("Cadastrar", use_container_width=True, type="primary"):
                if rev_nome.strip():
                    inter.cadastrar_revendedora(db, rev_nome, rev_cidade, rev_contato)
                    st.success(f"Revendedora cadastrada!")
                    st.rerun()
                else:
                    st.error("Informe o nome.")

        st.divider()

        if not revendedoras:
            st.info("Nenhuma revendedora cadastrada.")
        else:
            st.markdown(f"**{len(revendedoras)} revendedora(s) ativa(s):**")
            for rev in revendedoras:
                col_r, col_btn = st.columns([4, 1])
                with col_r:
                    st.markdown(f"**{rev['nome']}** -- {rev.get('cidade', '--')} -- {rev.get('contato', '--')}")
                    st.caption(f"Cadastrada em: {rev['criado_em'][:10]}")
                with col_btn:
                    if st.button("Remover", key=f"del_rev_{rev['id']}", use_container_width=True):
                        inter.desativar_revendedora(db, rev["id"])
                        st.rerun()
                st.divider()


# =========================================================================
# PAGINA 4: DASHBOARD
# =========================================================================
elif pagina == "\U0001f4ca Dashboard":

    st.markdown("## \U0001f4ca Dashboard")

    stats = db.estatisticas()

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Total de anuncios", stats["total_anuncios"])
    col2.metric("Anuncios ativos", stats["ativos"])
    col3.metric("Preco medio", formatar_preco(stats["preco_medio"]))
    col4.metric("Maior desconto FIPE", f"{stats['maior_desconto']:.0f}%")

    st.divider()

    st.markdown("### Melhores Oportunidades (maior desconto FIPE)")

    todos = db.buscar_anuncios(desconto_min=1, limite=20)

    if todos:
        df = pd.DataFrame(todos)
        colunas = ["titulo", "preco", "preco_fipe", "desconto_fipe",
                   "ano", "km", "cidade", "estado", "ia_recomendacao"]
        colunas_existentes = [c for c in colunas if c in df.columns]
        df_display = df[colunas_existentes].copy()
        df_display.columns = [c.replace("_", " ").title() for c in df_display.columns]
        st.dataframe(df_display, use_container_width=True, hide_index=True)

        if "preco" in df.columns and len(df) > 1:
            fig_hist = px.histogram(
                df, x="preco", nbins=20,
                title="Distribuicao de Precos",
                labels={"preco": "Preco (R$)", "count": "Qtd"},
            )
            fig_hist.update_xaxes(tickprefix="R$ ", tickformat=",")
            st.plotly_chart(fig_hist, use_container_width=True)
    else:
        st.info("Nenhum dado ainda. Faca uma busca em Buscar Carros.")


# =========================================================================
# PAGINA 5: CONFIGURACOES
# =========================================================================
elif pagina == "\u2699\ufe0f Configura\u00e7\u00f5es":

    st.markdown("## \u2699\ufe0f Configura\u00e7\u00f5es")

    st.markdown("### Email e Alertas")
    st.info(
        "Configure as variaveis abaixo no arquivo .env\n\n"
        "```\n"
        "ANTHROPIC_API_KEY=sk-ant-...\n"
        "EMAIL_REMETENTE=carradar@gmail.com\n"
        "EMAIL_SENHA=xxxx xxxx xxxx xxxx\n"
        "EMAIL_DESTINATARIO=cliente@gmail.com\n"
        "```"
    )

    st.markdown("### Parametros de Busca")
    st.markdown(
        "Os parametros de busca (carro, estado, preco) sao definidos diretamente "
        "na pagina **Buscar Carros** antes de cada busca."
    )

    st.markdown("### Banco de Dados")
    col1, col2 = st.columns(2)
    with col1:
        total = db.conn.execute("SELECT COUNT(*) FROM anuncios").fetchone()[0]
        st.metric("Total de anuncios no banco", total)
    with col2:
        wl = db.conn.execute("SELECT COUNT(*) FROM watchlist").fetchone()[0]
        st.metric("Na watchlist", wl)

    col_btn1, col_btn2 = st.columns(2)
    with col_btn1:
        if st.button("Limpar anuncios nao salvos (>24h)", use_container_width=True):
            removidos = db.limpar_anuncios_antigos(horas=24)
            st.success(f"Removidos {removidos} anuncios antigos.")
            st.rerun()

    with col_btn2:
        if "confirmar_limpeza" not in st.session_state:
            st.session_state.confirmar_limpeza = False
        if st.button("Limpar banco completo", use_container_width=True):
            st.session_state.confirmar_limpeza = True

    if st.session_state.get("confirmar_limpeza"):
        st.warning("Isso apagara TODOS os anuncios. Tem certeza?")
        col_sim, col_nao = st.columns(2)
        with col_sim:
            if st.button("Confirmar limpeza", type="primary", use_container_width=True):
                db.conn.execute("DELETE FROM anuncios")
                db.conn.execute("DELETE FROM historico_preco")
                db.conn.commit()
                st.session_state.confirmar_limpeza = False
                st.success("Banco limpo!")
                st.rerun()
        with col_nao:
            if st.button("Cancelar", use_container_width=True):
                st.session_state.confirmar_limpeza = False
                st.rerun()
