# coding: utf-8
import os
import re
import json
import uuid
from datetime import datetime

import anthropic
from dotenv import load_dotenv

from scraper import buscar_carros
from fipe import consultar_fipe, calcular_desconto_fipe
from database import Database
from alertas import verificar_watchlist
from fraude import calcular_score_confiabilidade

load_dotenv()

_client = None

def get_client():
    global _client
    if _client is None:
        api_key = os.environ.get("ANTHROPIC_API_KEY")
        if not api_key:
            raise ValueError("ANTHROPIC_API_KEY nao configurado no .env")
        _client = anthropic.Anthropic(api_key=api_key)
    return _client


def analisar_anuncio_com_ia(anuncio):
    desconto = anuncio.get("desconto_fipe", 0)
    preco_fipe = anuncio.get("preco_fipe_exib", "nao consultado")

    prompt = (
        "Voce e um especialista em carros usados no Brasil.\n"
        "Analise este anuncio da OLX e responda APENAS com JSON valido.\n\n"
        "ANUNCIO:\n"
        f"  Titulo:      {anuncio.get('titulo', '')}\n"
        f"  Preco:       {anuncio.get('preco_exib', '')}\n"
        f"  Preco FIPE:  {preco_fipe}\n"
        f"  Desconto:    {desconto:.1f}% abaixo da FIPE\n"
        f"  Ano:         {anuncio.get('ano', '')}\n"
        f"  KM:          {anuncio.get('km', '')}\n"
        f"  Cambio:      {anuncio.get('cambio', '')}\n"
        f"  Cidade:      {anuncio.get('cidade', '')}/{anuncio.get('estado', '')}\n\n"
        "RESPONDA EXATAMENTE neste formato JSON:\n"
        "{\n"
        '  "score": numero de 1 a 10,\n'
        '  "alertas": ["lista de alertas"],\n'
        '  "pontos_positivos": ["lista de positivos"],\n'
        '  "recomendacao": "COMPRAR" ou "INVESTIGAR" ou "IGNORAR",\n'
        '  "justificativa": "explicacao em 1-2 frases"\n'
        "}"
    )

    try:
        client = get_client()
        msg = client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=400,
            messages=[{"role": "user", "content": prompt}],
        )
        texto = msg.content[0].text.strip()
        if texto.startswith("```"):
            linhas = texto.split("\n")
            texto = "\n".join(linhas[1:-1])
        return json.loads(texto)
    except Exception as e:
        print(f"Erro na analise IA: {e}")
        return {
            "score": 5,
            "alertas": [],
            "pontos_positivos": [],
            "recomendacao": "INVESTIGAR",
            "justificativa": "Analise IA indisponivel.",
        }


class CarRadarAgent:

    def __init__(self, db_path=None):
        self.db = Database(db_path) if db_path else Database()
        self.stats = {
            "coletados": 0,
            "removidos_qualidade": 0,
            "removidos_estado": 0,
            "removidos_ano": 0,
            "removidos_golpe": 0,
            "duplicados": 0,
            "novos_salvos": 0,
            "ano_min_buscado": 0,
            "ano_max_buscado": 9999,
            "estado_buscado": "",
            "preco_max_buscado": 0,
            "estados_rejeitados": {},   # e.g. {"SP": 23, "RJ": 12}
        }

    def buscar_e_analisar(
        self,
        busca,
        estado="pa",
        preco_min=0,
        preco_max=0,
        max_paginas=2,
        usar_fipe=True,
        usar_ia=False,
        ano_min=0,
        ano_max=9999,
    ):
        print(f"\n{'='*50}")
        print(f"CarRadar - {datetime.now().strftime('%d/%m/%Y %H:%M')}")
        print(f"{'='*50}")

        # ID unico desta busca — usado para separar resultados de buscas diferentes na UI
        busca_id = str(uuid.uuid4())
        self.stats["busca_id"] = busca_id

        # Salva parametros da busca para feedback ao usuario
        self.stats["ano_min_buscado"] = ano_min
        self.stats["ano_max_buscado"] = ano_max
        self.stats["estado_buscado"] = estado.upper() if estado else ""
        self.stats["preco_max_buscado"] = preco_max

        print("\nETAPA 1: Coletando anuncios da OLX...")
        anuncios_raw = buscar_carros(
            busca=busca,
            estado=estado,
            preco_min=preco_min,
            preco_max=preco_max,
            max_paginas=max_paginas,
        )

        self.stats["coletados"] = len(anuncios_raw)

        if not anuncios_raw:
            print("Nenhum anuncio coletado.")
            return []

        # Filtro de qualidade — remove sucatas, batidos, pecas, leilao
        # Verifica titulo E descricao para pegar casos onde a palavra esta so na descricao
        BLOQUEADAS = [
            "sucata", "batido", "sinistrado", "para peca", "leilao",
            "inundado", "recuperado", "motor fundido", "sem motor",
            "bloco", "lataria", "funilaria",
            "veio de leilao", "recuperado de leilao", "ex-leilao", "ex leilao",
        ]
        antes = len(anuncios_raw)
        anuncios_raw = [
            a for a in anuncios_raw
            if not any(
                p in (a.get("titulo", "") + " " + a.get("descricao", "")).lower()
                for p in BLOQUEADAS
            )
        ]
        removidos_qualidade = antes - len(anuncios_raw)
        self.stats["removidos_qualidade"] = removidos_qualidade
        if removidos_qualidade:
            print(f"Filtro qualidade: removidos {removidos_qualidade} anuncios (sucata/batido/peca)")

        # Filtro de revendedoras — remove anuncios de lojas/concessionarias
        # Queremos apenas vendedores particulares. Revendedoras ja tem o carro precificado
        # com margem, nao ha oportunidade de intermediacao.
        PALAVRAS_LOJA = [
            "seminovos", "semi novos", "multimarcas", "multi marcas",
            "revendedora", "revenda", "concessionaria", "concessionária",
            "nossa loja", "nosso estoque", "venha nos visitar", "visite-nos",
            "loja autorizada", "estoque completo", "fale conosco",
            "financiamento proprio", "cnpj", "pessoa juridica",
            "parcelas no cartao", "aceitamos troca", "48x", "60x",
        ]
        antes = len(anuncios_raw)
        revendedora_rejeitados = []
        anuncios_filtrados = []
        for a in anuncios_raw:
            tipo = a.get("tipo_vendedor", "").lower()
            texto = (a.get("titulo", "") + " " + a.get("descricao", "")).lower()
            eh_loja = (
                tipo in ("pro", "professional", "store", "loja") or
                any(p in texto for p in PALAVRAS_LOJA)
            )
            if eh_loja:
                revendedora_rejeitados.append(a)
            else:
                anuncios_filtrados.append(a)
        anuncios_raw = anuncios_filtrados
        removidos_revendedora = len(revendedora_rejeitados)
        self.stats["removidos_revendedora"] = removidos_revendedora
        if removidos_revendedora:
            print(f"Filtro revendedora: removidos {removidos_revendedora} anuncios de lojas/concessionarias")
            for a in revendedora_rejeitados[:3]:
                print(f"  - {a.get('titulo','')[:50]} | tipo={a.get('tipo_vendedor','')}")

        # Filtro por estado
        # OLX retorna o campo estado como nome completo ("Para") ou sigla ("PA")
        # Normalizamos os dois para a sigla de 2 letras antes de comparar.
        NOME_PARA_SIGLA = {
            "acre": "ac", "alagoas": "al", "amapa": "ap",
            "amazonas": "am", "bahia": "ba", "ceara": "ce",
            "distrito federal": "df", "espirito santo": "es",
            "goias": "go", "maranhao": "ma", "mato grosso do sul": "ms",
            "mato grosso": "mt", "minas gerais": "mg", "para": "pa",
            "paraiba": "pb", "parana": "pr", "pernambuco": "pe", "piaui": "pi",
            "rio de janeiro": "rj", "rio grande do norte": "rn",
            "rio grande do sul": "rs", "rondonia": "ro", "roraima": "rr",
            "santa catarina": "sc", "sao paulo": "sp", "sergipe": "se",
            "tocantins": "to",
        }

        # Cidades por estado para filtrar quando o campo estado vem vazio do OLX
        CIDADES_POR_ESTADO = {
            "pa": [
                "belem", "ananindeua", "santarem", "maraba", "castanhal", "paragominas",
                "tucurui", "parauapebas", "itaituba", "abaetetuba", "tome-acu", "obidos",
                "altamira", "barcarena", "cameta", "benevides", "marituba", "braganca",
                "capanema", "tailandia", "redencao", "xinguara", "breves", "vigia",
                "salinopolis", "sao miguel do guama", "moju", "igarape-miri",
                "curuca", "marapanim", "alenquer", "monte alegre", "almeirim",
                "pacaja", "novo repartimento", "sao felix do xingu", "agua azul do norte",
                "conceicao do araguaia", "redenção", "tucuma", "ourilandia do norte",
            ],
            "sp": [
                "sao paulo", "campinas", "guarulhos", "osasco", "santo andre", "sorocaba",
                "ribeirao preto", "sao jose dos campos", "santos", "mogi das cruzes",
                "sao bernardo do campo", "diadema", "jundiai", "piracicaba", "bauru",
                "sao carlos", "limeira", "taubate", "franca", "araras", "americana",
                "marilia", "presidente prudente", "sao jose do rio preto", "vinhedo",
                "indaiatuba", "itu", "botucatu", "catanduva", "valinhos", "louveira",
                "sumare", "hortolandia", "paulinia", "itatiba", "atibaia", "braganca paulista",
                "sao roque", "itapevi", "jandira", "barueri", "carapicuiba", "cotia",
                "taboao da serra", "embu das artes", "maua", "ribeirao pires", "rio grande da serra",
                "suzano", "ferraz de vasconcelos", "pocos de caldas", "araçatuba",
            ],
            "rj": [
                "rio de janeiro", "niteroi", "nova iguacu", "duque de caxias", "sao goncalo",
                "petropolis", "volta redonda", "campos dos goytacazes", "macae", "resende",
                "barra mansa", "nova friburgo", "angra dos reis", "cabo frio", "buzios",
                "teresopolis", "sao joao de meriti", "belford roxo", "queimados",
            ],
            "mg": [
                "belo horizonte", "uberlandia", "contagem", "juiz de fora", "betim",
                "montes claros", "ribeirao das neves", "uberaba", "pocos de caldas",
                "governador valadares", "ipatinga", "sete lagoas", "divinopolis",
                "santa luzia", "ibirité", "vespasiano", "patos de minas",
            ],
            "am": [
                "manaus", "parintins", "itacoatiara", "manacapuru", "coari",
                "tefé", "tabatinga", "maues", "humaitá",
            ],
            "go": [
                "goiania", "aparecida de goiania", "anapolis", "rio verde", "luziania",
                "caldas novas", "itumbiara", "senador canedo", "trindade", "catalao",
                "jatai", "formosa", "novo gama", "valparaiso de goias",
            ],
            "pr": [
                "curitiba", "londrina", "maringa", "ponta grossa", "cascavel",
                "sao jose dos pinhais", "foz do iguacu", "colombo", "guarapuava",
                "araucaria", "toledo", "almirante tamandare", "campo largo",
                "fazenda rio grande", "pinhais", "piraquara",
            ],
            "rs": [
                "porto alegre", "caxias do sul", "pelotas", "canoas", "santa maria",
                "novo hamburgo", "sao leopoldo", "gravataí", "viamao", "passo fundo",
                "sapucaia do sul", "uruguaiana", "rio grande", "alvorada", "cachoeirinha",
            ],
            "sc": [
                "florianopolis", "joinville", "blumenau", "sao jose", "criciuma",
                "chapeco", "itajai", "lages", "jaragua do sul", "palhoca",
                "biguacu", "navegantes", "balneario camboriu", "tubarao", "concordia",
            ],
            "ba": [
                "salvador", "feira de santana", "vitoria da conquista", "camacari",
                "itabuna", "ilheus", "juazeiro", "lauro de freitas", "simoes filho",
                "camaçari", "paulo afonso",
            ],
            "ce": [
                "fortaleza", "caucaia", "juazeiro do norte", "maracanau", "sobral",
                "crato", "iguatu", "maranguape", "pacatuba",
            ],
            "pe": [
                "recife", "caruaru", "petrolina", "olinda", "paulista",
                "jaboatao dos guararapes", "camaragibe", "garanhuns", "vitoria de santo antao",
            ],
            "mt": [
                "cuiaba", "varzea grande", "sinop", "rondonopolis", "tangara da serra",
                "sorriso", "lucas do rio verde", "primavera do leste", "barra do garcas",
                "caceres", "alta floresta", "colider",
            ],
            "ms": [
                "campo grande", "dourados", "tres lagoas", "corumba", "ponta pora",
                "aquidauana", "naviraí", "nova andradina",
            ],
            "df": ["brasilia", "taguatinga", "ceilandia", "gama", "sobradinho", "planaltina"],
            "es": ["vitoria", "vila velha", "cariacica", "serra", "cachoeiro de itapemirim"],
            "rn": ["natal", "mossoro", "parnamirim", "caicó"],
            "pb": ["joao pessoa", "campina grande", "patos", "bayeux"],
            "al": ["maceio", "arapiraca", "palmeira dos indios"],
            "se": ["aracaju", "nossa senhora do socorro", "lagarto"],
            "pi": ["teresina", "parnaiba", "picos"],
            "ma": ["sao luis", "imperatriz", "timon", "caxias", "codó"],
            "ro": ["porto velho", "ji-parana", "ariquemes", "cacoal"],
            "rr": ["boa vista", "rorainopolis"],
            "ap": ["macapa", "santana"],
            "to": ["palmas", "araguaina", "gurupi"],
            "ac": ["rio branco", "cruzeiro do sul"],
        }

        import unicodedata

        def _normalizar(s):
            s = s.lower().strip()
            return ''.join(c for c in unicodedata.normalize('NFD', s)
                           if unicodedata.category(c) != 'Mn')

        def _sigla(s):
            n = _normalizar(s)
            if len(n) == 2:
                return n
            # Formato "Cidade - UF" (ex: "Campinas - SP", "Contagem - MG")
            if " - " in n:
                sufixo = n.split(" - ")[-1].strip()
                if len(sufixo) == 2:
                    return sufixo
            return NOME_PARA_SIGLA.get(n, n)

        def _anuncio_do_estado(a, est_alvo):
            est = a.get("estado", "").strip()
            if est:
                sig = _sigla(est)
                # Se a sigla extraida tem 2 letras, e a comparacao e direta
                if len(sig) == 2:
                    return sig == est_alvo
                # Sigla nao reconhecida — tenta pela cidade abaixo

            # Sem campo estado (ou estado nao reconhecido): verifica por cidade
            cidade = _normalizar(a.get("cidade", ""))
            if not cidade:
                # Sem nenhuma info de localizacao: rejeita para nao poluir o resultado
                return False
            # Verifica se cidade pertence ao estado alvo
            for c in CIDADES_POR_ESTADO.get(est_alvo, []):
                if cidade.startswith(_normalizar(c)):
                    return True  # cidade conhecida do estado alvo
            # Verifica se cidade pertence claramente a outro estado
            for sigla, cidades in CIDADES_POR_ESTADO.items():
                if sigla == est_alvo:
                    continue
                for c in cidades:
                    if cidade.startswith(_normalizar(c)):
                        return False  # cidade conhecida de outro estado
            # Cidade pequena desconhecida: rejeita — melhor perder um anuncio
            # do que mostrar carros de outros estados ao usuario
            return False

        if estado and estado.lower() != "todos":
            estado_lower = estado.lower()
            antes = len(anuncios_raw)
            rejeitados = []
            aceitos = []
            for a in anuncios_raw:
                if _anuncio_do_estado(a, estado_lower):
                    aceitos.append(a)
                else:
                    rejeitados.append(a)
            anuncios_raw = aceitos
            removidos = len(rejeitados)
            self.stats["removidos_estado"] = removidos
            # Contagem por estado para mostrar na UI
            contagem = {}
            for a in rejeitados:
                sigla_rej = _sigla(a.get("estado", "") or a.get("cidade", "estado desconhecido"))
                contagem[sigla_rej.upper()] = contagem.get(sigla_rej.upper(), 0) + 1
            self.stats["estados_rejeitados"] = contagem
            if removidos:
                print(f"Filtro estado ({estado.upper()}): removidos {removidos} anuncios de outros estados")
                print(f"  Distribuicao: {contagem}")
                print("Amostra rejeitada (primeiros 5):")
                for a in rejeitados[:5]:
                    print(f"  cidade={a.get('cidade','')} | estado={a.get('estado','')} | titulo={a.get('titulo','')[:40]}")

        # Filtro por ano
        def extrair_ano(a):
            ano_str = str(a.get("ano", ""))
            try:
                v = int(ano_str[:4]) if ano_str else 0
                if v:
                    return v
            except (ValueError, TypeError):
                pass
            m = re.search(r'\b(19[89]\d|20[0-3]\d)\b', a.get("titulo", ""))
            return int(m.group(1)) if m else 0

        if ano_min > 0 or ano_max < 9999:
            antes = len(anuncios_raw)
            anuncios_raw = [
                a for a in anuncios_raw
                if ano_min <= extrair_ano(a) <= ano_max or extrair_ano(a) == 0
            ]
            self.stats["removidos_ano"] = antes - len(anuncios_raw)
            print(f"Filtro de ano ({ano_min}-{ano_max}): {antes} -> {len(anuncios_raw)}")

        # Filtra novos
        novos = []
        atualizados = 0
        for a in anuncios_raw:
            existente = self.db.buscar_por_id(a["id"])
            if existente:
                if existente["preco"] != a["preco"]:
                    self.db.registrar_preco(a["id"], a["preco"])
                    self.db.conn.execute(
                        "UPDATE anuncios SET preco=?, preco_exib=?, atualizado_em=? WHERE id=?",
                        (a["preco"], a["preco_exib"], datetime.now().isoformat(), a["id"])
                    )
                    self.db.conn.commit()
                    atualizados += 1
            else:
                novos.append(a)

        duplicados = len(anuncios_raw) - len(novos)
        self.stats["duplicados"] = duplicados
        print(f"Novos: {len(novos)} | Atualizados: {atualizados} | Duplicados: {duplicados}")

        if not novos:
            verificar_watchlist(self.db)
            return []

        # Processa novos
        processados = []
        for i, anuncio in enumerate(novos, 1):
            print(f"\n[{i}/{len(novos)}] {anuncio.get('titulo', '')[:50]}")

            # Extrai ano do titulo se necessario
            ano_num = extrair_ano(anuncio)
            if ano_num and not anuncio.get("ano"):
                anuncio["ano"] = str(ano_num)

            # FIPE
            desconto_info = {}
            preco_fipe_num = 0
            if usar_fipe:
                titulo = anuncio.get("titulo", "")
                partes = titulo.split()
                marca_busca = partes[0] if partes else busca
                modelo_busca = partes[1] if len(partes) > 1 else busca
                try:
                    resultado_fipe = consultar_fipe(marca_busca, modelo_busca, ano_num)
                    if resultado_fipe:
                        preco_fipe_num = resultado_fipe["preco_num"]
                        preco_anuncio = anuncio["preco"]
                        # Sanity check: se o preco do anuncio for mais de 2x o FIPE,
                        # provavelmente encontrou o modelo errado (ex: Civic 2004 vs Civic 2021)
                        ratio = (preco_anuncio / preco_fipe_num) if preco_fipe_num > 0 else 0
                        if ratio > 2.0:
                            print("   FIPE: modelo provavelmente errado "
                                  + "(" + str(resultado_fipe.get("Valor", "?")) + " para "
                                  + "R$" + str(preco_anuncio) + ") - ignorando")
                            preco_fipe_num = 0
                        else:
                            desc = calcular_desconto_fipe(preco_anuncio, preco_fipe_num)
                            anuncio["preco_fipe"] = preco_fipe_num
                            anuncio["preco_fipe_exib"] = resultado_fipe.get("Valor", "")
                            anuncio["desconto_fipe"] = desc.get("percentual", 0)
                            anuncio["fipe_classificacao"] = desc.get("classificacao", "")
                            print("   FIPE: " + str(resultado_fipe.get("Valor", "?"))
                                  + " | Desconto: " + str(round(anuncio["desconto_fipe"], 1)) + "%")
                except Exception as e:
                    print(f"   FIPE erro: {e}")

            # Deteccao de Golpe
            # Roda apos a FIPE para usar a razao preco/FIPE como sinal de fraude.
            print("   Verificando confiabilidade...")
            fraude = calcular_score_confiabilidade(anuncio, preco_fipe=preco_fipe_num)
            anuncio["fraude_score"]         = fraude["fraude_score"]
            anuncio["fraude_classificacao"] = fraude["fraude_classificacao"]
            anuncio["fraude_sinais"]        = fraude["fraude_sinais"]

            anuncio["busca_id"] = busca_id

            if fraude["fraude_score"] < 50:
                print(f"   Descartado como PROVAVEL GOLPE (score {fraude['fraude_score']}/100)")
                self.stats["removidos_golpe"] = self.stats.get("removidos_golpe", 0) + 1
                # Salva no banco mesmo assim (marcado), para nao reprocessar
                self.db.salvar_anuncio(anuncio)
                continue

            # IA
            ia_resultado = {}
            if usar_ia:
                print("   Analisando com IA...")
                ia_resultado = analisar_anuncio_com_ia({**anuncio, **desconto_info})
                print(f"   IA: {ia_resultado.get('recomendacao','?')} (score {ia_resultado.get('score','?')})")

            # Salva no banco (merge ia_resultado no anuncio antes de salvar)
            anuncio_completo = {**anuncio, **ia_resultado}
            self.db.salvar_anuncio(anuncio_completo)
            processados.append(anuncio_completo)

        self.stats["novos_salvos"] = len(processados)
        golpes = self.stats.get("removidos_golpe", 0)
        print(f"\nConcluido: {len(processados)} novos anuncios salvos.")
        if golpes:
            print(f"   {golpes} anuncio(s) descartados como provavel golpe.")
        verificar_watchlist(self.db)
        return processados


if __name__ == "__main__":
    agent = CarRadarAgent()
    agent.buscar_e_analisar("civic", "pa", preco_max=80000, usar_fipe=True)
