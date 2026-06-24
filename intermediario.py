"""
intermediario.py -- CarRadar
Modulo do Intermediario (Olheiro).

O QUE FAZ:
  Gerencia o fluxo de trabalho do olheiro apos encontrar uma oportunidade:
  1. Reserva o carro (marca como "EM NEGOCIACAO") para nao oferecer
     o mesmo veiculo para duas revendedoras ao mesmo tempo.
  2. Registra para qual revendedora o carro foi oferecido e o resultado.
  3. Calcula a comissao estimada por negocio.
  4. Mantem historico de performance do olheiro.

FLUXO TIPICO:
  Carro aparece no relatorio
    -> Olheiro clica "Iniciar Negociacao"
    -> Sistema marca o carro como EM_NEGOCIACAO
    -> Olheiro contata o vendedor, confirma que o carro existe
    -> Olheiro registra oferta para uma revendedora parceira
    -> Revendedora aceita -> Negocio FECHADO -> comissao calculada
    -> Revendedora recusa -> Olheiro tenta outra revendedora ou desiste
"""

from datetime import datetime
from database import Database


# -- Status possiveis de uma negociacao ---------------------------------------
STATUS_NEGOCIACAO = {
    "EM_NEGOCIACAO": "Em Negociacao",
    "OFERTA_ENVIADA": "Oferta Enviada",
    "FECHADO": "Fechado",
    "DESISTIU": "Desistiu",
}

# -- Resultado de uma oferta para revendedora ---------------------------------
RESULTADO_OFERTA = {
    "AGUARDANDO": "Aguardando resposta",
    "INTERESSADA": "Revendedora interessada",
    "RECUSOU": "Revendedora recusou",
    "FECHADO": "Negocio fechado",
}

# -- Comissao padrao (%) ------------------------------------------------------
COMISSAO_PADRAO_PCT = 3.0


# -- Funcoes de Revendedoras --------------------------------------------------

def cadastrar_revendedora(db, nome, cidade="", contato=""):
    """Cadastra uma revendedora parceira."""
    db.conn.execute(
        "INSERT OR IGNORE INTO revendedoras (nome, cidade, contato, ativo, criado_em) "
        "VALUES (?, ?, ?, 1, ?)",
        (nome.strip(), cidade.strip(), contato.strip(), datetime.now().isoformat())
    )
    db.conn.commit()


def listar_revendedoras(db):
    """Retorna todas as revendedoras ativas."""
    cursor = db.conn.execute(
        "SELECT * FROM revendedoras WHERE ativo = 1 ORDER BY nome"
    )
    return [dict(row) for row in cursor.fetchall()]


def desativar_revendedora(db, revendedora_id):
    """Remove uma revendedora da lista ativa (nao apaga historico)."""
    db.conn.execute(
        "UPDATE revendedoras SET ativo = 0 WHERE id = ?",
        (revendedora_id,)
    )
    db.conn.commit()


# -- Funcoes de Negociacao ----------------------------------------------------

def iniciar_negociacao(db, anuncio_id, observacao=""):
    """
    Marca um anuncio como EM NEGOCIACAO.
    Impede que o mesmo carro seja oferecido simultaneamente
    para multiplas revendedoras sem controle.
    """
    agora = datetime.now().isoformat()
    db.conn.execute(
        "INSERT OR IGNORE INTO negociacoes "
        "(anuncio_id, status, observacao, iniciada_em, atualizada_em) "
        "VALUES (?, 'EM_NEGOCIACAO', ?, ?, ?)",
        (anuncio_id, observacao, agora, agora)
    )
    db.conn.commit()
    print("Negociacao iniciada para anuncio " + str(anuncio_id))


def atualizar_status_negociacao(db, anuncio_id, novo_status, observacao=""):
    """Atualiza o status de uma negociacao em andamento."""
    if novo_status not in STATUS_NEGOCIACAO:
        print("Status invalido: " + novo_status)
        return
    db.conn.execute(
        "UPDATE negociacoes SET status = ?, observacao = ?, atualizada_em = ? "
        "WHERE anuncio_id = ?",
        (novo_status, observacao, datetime.now().isoformat(), anuncio_id)
    )
    db.conn.commit()


def buscar_negociacao(db, anuncio_id):
    """Retorna a negociacao ativa de um anuncio, se existir."""
    cursor = db.conn.execute(
        "SELECT * FROM negociacoes WHERE anuncio_id = ?",
        (anuncio_id,)
    )
    row = cursor.fetchone()
    return dict(row) if row else None


def listar_negociacoes_ativas(db):
    """Retorna todas as negociacoes em andamento com dados do anuncio."""
    cursor = db.conn.execute("""
        SELECT n.*, a.titulo, a.preco, a.preco_fipe, a.desconto_fipe,
               a.url, a.foto, a.cidade, a.estado, a.ano, a.km
        FROM negociacoes n
        INNER JOIN anuncios a ON n.anuncio_id = a.id
        WHERE n.status NOT IN ('FECHADO', 'DESISTIU')
        ORDER BY n.iniciada_em DESC
    """)
    return [dict(row) for row in cursor.fetchall()]


def listar_historico_negociacoes(db, limite=50):
    """Retorna o historico completo de negociacoes (incluindo fechadas)."""
    cursor = db.conn.execute("""
        SELECT n.*, a.titulo, a.preco, a.preco_fipe, a.desconto_fipe,
               a.url, a.cidade, a.estado, a.ano, a.km
        FROM negociacoes n
        INNER JOIN anuncios a ON n.anuncio_id = a.id
        ORDER BY n.atualizada_em DESC
        LIMIT ?
    """, (limite,))
    return [dict(row) for row in cursor.fetchall()]


# -- Funcoes de Oferta para Revendedora ---------------------------------------

def registrar_oferta(db, anuncio_id, revendedora_id, comissao_pct=COMISSAO_PADRAO_PCT, observacao=""):
    """
    Registra que o olheiro ofereceu este carro para uma revendedora.
    Atualiza automaticamente o status da negociacao para OFERTA_ENVIADA.
    """
    preco_anuncio = 0
    anuncio = db.buscar_por_id(anuncio_id)
    if anuncio:
        preco_anuncio = anuncio.get("preco", 0)

    valor_comissao = round(preco_anuncio * (comissao_pct / 100))

    db.conn.execute(
        "INSERT INTO ofertas "
        "(anuncio_id, revendedora_id, comissao_pct, valor_comissao_estimado, "
        "resultado, observacao, oferta_em) "
        "VALUES (?, ?, ?, ?, 'AGUARDANDO', ?, ?)",
        (anuncio_id, revendedora_id, comissao_pct, valor_comissao,
         observacao, datetime.now().isoformat())
    )
    db.conn.commit()

    # Atualiza status da negociacao
    atualizar_status_negociacao(db, anuncio_id, "OFERTA_ENVIADA")
    print("Oferta registrada para revendedora " + str(revendedora_id) +
          " | Comissao estimada: R$ " + str(valor_comissao))


def atualizar_resultado_oferta(db, oferta_id, resultado, valor_real=0):
    """
    Atualiza o resultado de uma oferta.
    Se FECHADO, registra o valor real da comissao e fecha a negociacao.
    """
    if resultado not in RESULTADO_OFERTA:
        print("Resultado invalido: " + resultado)
        return

    db.conn.execute(
        "UPDATE ofertas SET resultado = ?, valor_comissao_real = ?, atualizada_em = ? "
        "WHERE id = ?",
        (resultado, valor_real, datetime.now().isoformat(), oferta_id)
    )
    db.conn.commit()

    # Se fechou, encerra a negociacao tambem
    if resultado == "FECHADO":
        cursor = db.conn.execute("SELECT anuncio_id FROM ofertas WHERE id = ?", (oferta_id,))
        row = cursor.fetchone()
        if row:
            atualizar_status_negociacao(db, row["anuncio_id"], "FECHADO")
            print("Negociacao FECHADA! Comissao real: R$ " + str(valor_real))


def listar_ofertas_do_anuncio(db, anuncio_id):
    """Retorna todas as ofertas feitas para um anuncio especifico."""
    cursor = db.conn.execute("""
        SELECT o.*, r.nome as revendedora_nome, r.cidade as revendedora_cidade
        FROM ofertas o
        LEFT JOIN revendedoras r ON o.revendedora_id = r.id
        WHERE o.anuncio_id = ?
        ORDER BY o.oferta_em DESC
    """, (anuncio_id,))
    return [dict(row) for row in cursor.fetchall()]


# -- Calculadora de Comissao --------------------------------------------------

def calcular_comissao(preco_veiculo, comissao_pct=COMISSAO_PADRAO_PCT):
    """
    Calcula a comissao estimada do intermediario.

    Parametros:
      preco_veiculo -> preco de venda esperado do veiculo (R$)
      comissao_pct  -> percentual de comissao (padrao: 3%)

    Retorna dicionario com:
      valor         -> valor em reais da comissao
      percentual    -> percentual usado
      descricao     -> texto formatado para exibir ao usuario
    """
    valor = round(preco_veiculo * (comissao_pct / 100))
    return {
        "valor": valor,
        "percentual": comissao_pct,
        "descricao": (
            str(comissao_pct) + "% de R$ " +
            str(preco_veiculo) + " = R$ " + str(valor)
        ),
    }


# -- Estatisticas de Performance ----------------------------------------------

def estatisticas_intermediario(db):
    """
    Retorna estatisticas de performance do intermediario.
    Usado no dashboard para acompanhar resultados.
    """
    # Total de negociacoes
    total = db.conn.execute("SELECT COUNT(*) FROM negociacoes").fetchone()[0]

    # Fechadas (ganhas)
    fechadas = db.conn.execute(
        "SELECT COUNT(*) FROM negociacoes WHERE status = 'FECHADO'"
    ).fetchone()[0]

    # Em andamento
    ativas = db.conn.execute(
        "SELECT COUNT(*) FROM negociacoes WHERE status NOT IN ('FECHADO', 'DESISTIU')"
    ).fetchone()[0]

    # Comissao total recebida (soma dos valores reais)
    comissao_row = db.conn.execute(
        "SELECT SUM(valor_comissao_real) FROM ofertas WHERE resultado = 'FECHADO'"
    ).fetchone()[0]
    comissao_total = int(comissao_row or 0)

    # Comissao media por negocio fechado
    comissao_media = round(comissao_total / fechadas) if fechadas > 0 else 0

    # Taxa de conversao
    taxa_conversao = round((fechadas / total) * 100, 1) if total > 0 else 0

    return {
        "total_negociacoes": total,
        "negociacoes_fechadas": fechadas,
        "negociacoes_ativas": ativas,
        "comissao_total": comissao_total,
        "comissao_media": comissao_media,
        "taxa_conversao_pct": taxa_conversao,
    }


# -- Teste rapido -------------------------------------------------------------
if __name__ == "__main__":
    from database import Database  # noqa — já importado no topo, mas repetido para clareza no bloco de teste

    with Database(":memory:") as db:
        print("=== Teste do Modulo do Intermediario ===\n")

        # Cadastra revendedoras
        cadastrar_revendedora(db, "Auto Silva", "Belem", "(91) 99999-0001")
        cadastrar_revendedora(db, "Mega Carros", "Ananindeua", "(91) 99999-0002")
        cadastrar_revendedora(db, "Norte Veiculos", "Castanhal", "(91) 99999-0003")

        revs = listar_revendedoras(db)
        print(str(len(revs)) + " revendedoras cadastradas:")
        for r in revs:
            print("  - " + r["nome"] + " (" + r["cidade"] + ")")

        # Simula um anuncio no banco
        db.salvar_anuncio({
            "id": "olx_001",
            "titulo": "Toyota Hilux SRV 2021",
            "preco": 155000,
            "preco_exib": "R$ 155.000",
            "url": "https://olx.com.br/anuncio/001",
            "cidade": "Belem", "estado": "PA",
            "ano": "2021", "km": "62.000 km",
            "cambio": "Automatico", "cor": "Branco",
            "foto": "", "data_pub": "2026-06-24",
            "preco_fipe": 180000,
            "preco_fipe_exib": "R$ 180.000",
            "desconto_fipe": 13.9,
            "coletado_em": datetime.now().isoformat(),
        })

        # Inicia negociacao
        iniciar_negociacao(db, "olx_001", "Vendedor confirmou por telefone")
        neg = buscar_negociacao(db, "olx_001")
        print("\nNegociacao iniciada: " + neg["status"])

        # Calcula comissao
        comissao = calcular_comissao(155000, 3.0)
        print("Comissao estimada: " + comissao["descricao"])

        # Oferece para Auto Silva
        registrar_oferta(db, "olx_001", revs[0]["id"], 3.0, "Enviado foto pelo WhatsApp")
        ofertas = listar_ofertas_do_anuncio(db, "olx_001")
        print("\nOferta registrada para: " + ofertas[0]["revendedora_nome"])
        print("Status: " + ofertas[0]["resultado"])

        # Auto Silva aceita e fecha
        atualizar_resultado_oferta(db, ofertas[0]["id"], "FECHADO", valor_real=4650)

        # Estatisticas
        stats = estatisticas_intermediario(db)
        print("\n=== Performance ===")
        print("Total negociacoes: " + str(stats["total_negociacoes"]))
        print("Fechadas: " + str(stats["negociacoes_fechadas"]))
        print("Comissao total: R$ " + str(stats["comissao_total"]))
        print("Taxa de conversao: " + str(stats["taxa_conversao_pct"]) + "%")
