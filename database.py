"""
database.py -- CarRadar
Gerencia o banco de dados SQLite do projeto.
"""

import sqlite3
import json
from datetime import datetime
from pathlib import Path


DB_PATH = Path(__file__).parent / "carradar.db"


class Database:

    def __init__(self, db_path=DB_PATH):
        self.conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self._criar_tabelas()
        self._criar_tabelas_intermediario()
        self._migrar_banco()

    def _criar_tabelas(self):
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS anuncios (
                id              TEXT PRIMARY KEY,
                titulo          TEXT NOT NULL,
                preco           INTEGER NOT NULL,
                preco_exib      TEXT,
                url             TEXT UNIQUE NOT NULL,
                cidade          TEXT,
                estado          TEXT,
                ano             TEXT,
                km              TEXT,
                cambio          TEXT,
                cor             TEXT,
                foto            TEXT,
                data_pub        TEXT,
                preco_fipe      INTEGER DEFAULT 0,
                preco_fipe_exib TEXT,
                desconto_fipe   REAL DEFAULT 0,
                fipe_mes        TEXT,
                fipe_codigo     TEXT,
                ativo           INTEGER DEFAULT 1,
                coletado_em     TEXT NOT NULL,
                atualizado_em   TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS historico_preco (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                anuncio_id      TEXT NOT NULL,
                preco           INTEGER NOT NULL,
                registrado_em   TEXT NOT NULL,
                FOREIGN KEY (anuncio_id) REFERENCES anuncios(id) ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS watchlist (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                anuncio_id      TEXT NOT NULL UNIQUE,
                preco_alvo      INTEGER DEFAULT 0,
                nota            TEXT,
                adicionado_em   TEXT NOT NULL,
                ultimo_alerta   TEXT,
                FOREIGN KEY (anuncio_id) REFERENCES anuncios(id) ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS alertas (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                anuncio_id      TEXT NOT NULL,
                tipo            TEXT NOT NULL,
                mensagem        TEXT,
                preco_anterior  INTEGER,
                preco_atual     INTEGER,
                enviado_em      TEXT NOT NULL,
                canal           TEXT DEFAULT 'email'
            );
            CREATE INDEX IF NOT EXISTS idx_anuncios_estado ON anuncios(estado);
            CREATE INDEX IF NOT EXISTS idx_anuncios_desconto ON anuncios(desconto_fipe DESC);
            CREATE INDEX IF NOT EXISTS idx_historico_anuncio ON historico_preco(anuncio_id, registrado_em);
        """)
        self.conn.commit()

    def _criar_tabelas_intermediario(self):
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS revendedoras (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                nome        TEXT NOT NULL,
                cidade      TEXT,
                contato     TEXT,
                ativo       INTEGER DEFAULT 1,
                criado_em   TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS negociacoes (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                anuncio_id    TEXT NOT NULL UNIQUE,
                status        TEXT NOT NULL DEFAULT 'EM_NEGOCIACAO',
                observacao    TEXT,
                iniciada_em   TEXT NOT NULL,
                atualizada_em TEXT NOT NULL,
                FOREIGN KEY (anuncio_id) REFERENCES anuncios(id)
            );
            CREATE TABLE IF NOT EXISTS ofertas (
                id                      INTEGER PRIMARY KEY AUTOINCREMENT,
                anuncio_id              TEXT NOT NULL,
                revendedora_id          INTEGER NOT NULL,
                comissao_pct            REAL DEFAULT 3.0,
                valor_comissao_estimado INTEGER DEFAULT 0,
                valor_comissao_real     INTEGER DEFAULT 0,
                resultado               TEXT DEFAULT 'AGUARDANDO',
                observacao              TEXT,
                oferta_em               TEXT NOT NULL,
                atualizada_em           TEXT,
                FOREIGN KEY (anuncio_id)     REFERENCES anuncios(id),
                FOREIGN KEY (revendedora_id) REFERENCES revendedoras(id)
            );
            CREATE INDEX IF NOT EXISTS idx_negociacoes_status ON negociacoes(status);
            CREATE INDEX IF NOT EXISTS idx_ofertas_anuncio ON ofertas(anuncio_id);
        """)
        self.conn.commit()

    def _migrar_banco(self):
        novas_colunas = [
            ("fraude_score",         "INTEGER DEFAULT NULL"),
            ("fraude_classificacao", "TEXT DEFAULT NULL"),
            ("fraude_sinais",        "TEXT DEFAULT NULL"),
            ("ia_score",             "INTEGER DEFAULT NULL"),
            ("ia_recomendacao",      "TEXT DEFAULT NULL"),
            ("ia_justificativa",     "TEXT DEFAULT NULL"),
            ("ia_alertas",           "TEXT DEFAULT NULL"),
            ("ia_positivos",         "TEXT DEFAULT NULL"),
            ("fotos_json",           "TEXT DEFAULT NULL"),
            ("descricao",            "TEXT DEFAULT NULL"),
        ]
        for col_nome, col_tipo in novas_colunas:
            try:
                self.conn.execute("ALTER TABLE anuncios ADD COLUMN " + col_nome + " " + col_tipo)
                self.conn.commit()
            except Exception:
                pass

        # Adiciona coluna busca_id — identifica qual busca gerou cada anuncio
        try:
            self.conn.execute("ALTER TABLE anuncios ADD COLUMN busca_id TEXT DEFAULT NULL")
            self.conn.commit()
        except Exception:
            pass

        # Limpa FIPE incorreta: anuncios com desconto < -20% tem preco_fipe de ano errado
        # (ex: Gol 2023 consultado como Gol 2014). Reseta para 0 para nao poluir resultados.
        try:
            self.conn.execute(
                "UPDATE anuncios SET preco_fipe = 0, preco_fipe_exib = NULL, "
                "desconto_fipe = 0, fipe_mes = NULL, fipe_codigo = NULL "
                "WHERE desconto_fipe < -20"
            )
            self.conn.commit()
        except Exception:
            pass

    def limpar_anuncios_antigos(self, horas=24):
        """
        Remove anuncios nao salvos na watchlist com mais de X horas.
        Mantem apenas: (1) anuncios na watchlist, (2) anuncios recentes.
        """
        try:
            cursor = self.conn.execute(
                "DELETE FROM anuncios "
                "WHERE id NOT IN (SELECT anuncio_id FROM watchlist) "
                "AND coletado_em < datetime('now', '-' || ? || ' hours')",
                (horas,)
            )
            self.conn.commit()
            return cursor.rowcount
        except Exception:
            return 0

    def salvar_anuncio(self, anuncio):
        agora = datetime.now().isoformat()
        try:
            fotos_json = json.dumps(anuncio.get("fotos", []), ensure_ascii=False) if anuncio.get("fotos") else None
            fraude_sinais_json = json.dumps(anuncio.get("fraude_sinais", []), ensure_ascii=False) if anuncio.get("fraude_sinais") is not None else None
            ia_alertas_json = json.dumps(anuncio.get("ia_alertas", []), ensure_ascii=False) if anuncio.get("ia_alertas") is not None else None
            ia_positivos_json = json.dumps(anuncio.get("ia_positivos", []), ensure_ascii=False) if anuncio.get("ia_positivos") is not None else None

            self.conn.execute("""
                INSERT OR REPLACE INTO anuncios (
                    id, titulo, preco, preco_exib, url, cidade, estado,
                    ano, km, cambio, cor, foto, data_pub,
                    preco_fipe, preco_fipe_exib, desconto_fipe, fipe_mes, fipe_codigo,
                    fraude_score, fraude_classificacao, fraude_sinais,
                    ia_score, ia_recomendacao, ia_justificativa, ia_alertas, ia_positivos,
                    fotos_json, descricao, busca_id,
                    ativo, coletado_em, atualizado_em
                ) VALUES (
                    :id, :titulo, :preco, :preco_exib, :url, :cidade, :estado,
                    :ano, :km, :cambio, :cor, :foto, :data_pub,
                    :preco_fipe, :preco_fipe_exib, :desconto_fipe, :fipe_mes, :fipe_codigo,
                    :fraude_score, :fraude_classificacao, :fraude_sinais,
                    :ia_score, :ia_recomendacao, :ia_justificativa, :ia_alertas, :ia_positivos,
                    :fotos_json, :descricao, :busca_id,
                    1, :coletado_em, :atualizado_em
                )
            """, {
                **anuncio,
                "preco_fipe":           anuncio.get("preco_fipe", 0),
                "preco_fipe_exib":      anuncio.get("preco_fipe_exib", ""),
                "desconto_fipe":        anuncio.get("desconto_fipe", 0),
                "fipe_mes":             anuncio.get("fipe_mes", ""),
                "fipe_codigo":          anuncio.get("fipe_codigo", ""),
                "fraude_score":         anuncio.get("fraude_score", None),
                "fraude_classificacao": anuncio.get("fraude_classificacao", None),
                "fraude_sinais":        fraude_sinais_json,
                "ia_score":             anuncio.get("ia_score", None),
                "ia_recomendacao":      anuncio.get("ia_recomendacao", None),
                "ia_justificativa":     anuncio.get("ia_justificativa", None),
                "ia_alertas":           ia_alertas_json,
                "ia_positivos":         ia_positivos_json,
                "fotos_json":           fotos_json,
                "descricao":            anuncio.get("descricao", None),
                "busca_id":             anuncio.get("busca_id", None),
                "coletado_em":          anuncio.get("coletado_em", agora),
                "atualizado_em":        agora,
            })
            self.conn.commit()
            return True
        except sqlite3.Error as e:
            print("Erro ao salvar anuncio " + str(anuncio.get("id")) + ": " + str(e))
            return False

    def registrar_preco(self, anuncio_id, preco):
        self.conn.execute(
            "INSERT INTO historico_preco (anuncio_id, preco, registrado_em) VALUES (?, ?, ?)",
            (anuncio_id, preco, datetime.now().isoformat())
        )
        self.conn.commit()

    def buscar_anuncios(self, estado=None, preco_max=0, desconto_min=0,
                        apenas_watchlist=False, busca_id=None, limite=100):
        where = ["a.ativo = 1"]
        params = []
        if busca_id:
            where.append("a.busca_id = ?")
            params.append(busca_id)
        if estado:
            where.append("a.estado = ?")
            params.append(estado.upper())
        if preco_max > 0:
            where.append("a.preco <= ?")
            params.append(preco_max)
        if desconto_min > 0:
            where.append("a.desconto_fipe >= ?")
            params.append(desconto_min)
        join = ""
        if apenas_watchlist:
            join = "INNER JOIN watchlist w ON a.id = w.anuncio_id"
            select_extra = ", w.preco_alvo, w.nota"
        else:
            select_extra = ", NULL as preco_alvo, NULL as nota"
        where_clause = " AND ".join(where)
        query = (
            "SELECT a.*" + select_extra +
            " FROM anuncios a " + join +
            " WHERE " + where_clause +
            " ORDER BY a.desconto_fipe DESC, a.preco ASC LIMIT ?"
        )
        params.append(limite)
        cursor = self.conn.execute(query, params)
        return [dict(row) for row in cursor.fetchall()]

    def buscar_por_id(self, anuncio_id):
        cursor = self.conn.execute("SELECT * FROM anuncios WHERE id = ?", (anuncio_id,))
        row = cursor.fetchone()
        return dict(row) if row else None

    def marcar_inativo(self, anuncio_id):
        self.conn.execute(
            "UPDATE anuncios SET ativo = 0, atualizado_em = ? WHERE id = ?",
            (datetime.now().isoformat(), anuncio_id)
        )
        self.conn.commit()

    def historico_de_preco(self, anuncio_id):
        cursor = self.conn.execute(
            "SELECT preco, registrado_em FROM historico_preco "
            "WHERE anuncio_id = ? ORDER BY registrado_em ASC",
            (anuncio_id,)
        )
        return [dict(row) for row in cursor.fetchall()]

    def adicionar_watchlist(self, anuncio_id, preco_alvo=0, nota=""):
        try:
            self.conn.execute(
                "INSERT OR IGNORE INTO watchlist (anuncio_id, preco_alvo, nota, adicionado_em) "
                "VALUES (?, ?, ?, ?)",
                (anuncio_id, preco_alvo, nota, datetime.now().isoformat())
            )
            self.conn.commit()
            return True
        except sqlite3.Error as e:
            print("Erro ao adicionar watchlist: " + str(e))
            return False

    def remover_watchlist(self, anuncio_id):
        self.conn.execute("DELETE FROM watchlist WHERE anuncio_id = ?", (anuncio_id,))
        self.conn.commit()

    def listar_watchlist(self):
        cursor = self.conn.execute("""
            SELECT a.*, w.preco_alvo, w.nota, w.adicionado_em, w.ultimo_alerta
            FROM watchlist w
            INNER JOIN anuncios a ON w.anuncio_id = a.id
            ORDER BY w.adicionado_em DESC
        """)
        return [dict(row) for row in cursor.fetchall()]

    def atualizar_preco_alvo(self, anuncio_id, preco_alvo):
        self.conn.execute(
            "UPDATE watchlist SET preco_alvo = ? WHERE anuncio_id = ?",
            (preco_alvo, anuncio_id)
        )
        self.conn.commit()

    def registrar_alerta(self, anuncio_id, tipo, mensagem,
                         preco_anterior=0, preco_atual=0, canal="email"):
        self.conn.execute(
            "INSERT INTO alertas (anuncio_id, tipo, mensagem, preco_anterior, "
            "preco_atual, enviado_em, canal) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (anuncio_id, tipo, mensagem, preco_anterior, preco_atual,
             datetime.now().isoformat(), canal)
        )
        self.conn.execute(
            "UPDATE watchlist SET ultimo_alerta = ? WHERE anuncio_id = ?",
            (datetime.now().isoformat(), anuncio_id)
        )
        self.conn.commit()

    def estatisticas(self):
        cursor = self.conn.execute("""
            SELECT
                COUNT(*) as total_anuncios,
                COUNT(CASE WHEN ativo = 1 THEN 1 END) as ativos,
                AVG(CASE WHEN ativo = 1 THEN preco END) as preco_medio,
                MIN(CASE WHEN ativo = 1 THEN preco END) as preco_minimo,
                MAX(CASE WHEN ativo = 1 THEN desconto_fipe END) as maior_desconto
            FROM anuncios
        """)
        row = cursor.fetchone()
        watchlist_count = self.conn.execute("SELECT COUNT(*) FROM watchlist").fetchone()[0]
        alertas_count = self.conn.execute(
            "SELECT COUNT(*) FROM alertas WHERE date(enviado_em) = date('now')"
        ).fetchone()[0]
        return {
            "total_anuncios": row["total_anuncios"] or 0,
            "ativos":         row["ativos"] or 0,
            "preco_medio":    int(row["preco_medio"] or 0),
            "preco_minimo":   row["preco_minimo"] or 0,
            "maior_desconto": row["maior_desconto"] or 0,
            "watchlist":      watchlist_count,
            "alertas_hoje":   alertas_count,
        }

    def fechar(self):
        self.conn.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.fechar()


if __name__ == "__main__":
    with Database(":memory:") as db:
        cursor = db.conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
        tabelas = [r[0] for r in cursor.fetchall()]
        print("Tabelas: " + str(tabelas))
        print("OK" if "revendedoras" in tabelas else "FALHOU")
