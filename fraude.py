"""
fraude.py -- CarRadar
Sistema de deteccao de possiveis golpes em anuncios da OLX.

COMO FUNCIONA:
  Calcula um Score de Confiabilidade (0-100) para cada anuncio baseado em:
  1. Sinais de preco  -> razao preco/FIPE fora do padrao de mercado
  2. Sinais de texto  -> expressoes tipicas de golpe na descricao/titulo
  3. Sinais de KM     -> quilometragem anormalmente baixa para o ano
  4. Sinais de fotos  -> quantidade de fotos (menos fotos = mais suspeito)

CLASSIFICACAO FINAL:
  80-100 -> CONFIAVEL       -- seguir normalmente no pipeline
  50-79  -> SUSPEITO        -- incluir no relatorio com alerta amarelo
   0-49  -> PROVAVEL GOLPE  -- descartar automaticamente

FAIXAS DE DESCONTO FIPE (regra de negocio):
  0-9%   -> preco normal
  10-24% -> bom negocio legitimo (faixa mais segura para revenda)
  25-34% -> investigar -- pode ser urgencia real ou inicio de golpe
  35%+   -> sinal vermelho -- desconto impossivel para particular honesto
"""

import re
import datetime
import unicodedata


# -- Palavras e frases tipicas de golpe ---------------------------------------
PALAVRAS_GOLPE = [
    "em viagem", "viagem de trabalho", "viagem a trabalho", "fora do pais",
    "fora do pais", "exterior", "morando fora", "mudanca de estado",
    "mudei de cidade", "transferencia de servico",
    "militar", "marinha", "exercito", "policia federal", "bombeiro",
    "urgencia extrema", "preciso vender hoje",
    "aceito qualquer oferta", "qualquer proposta", "qualquer oferta",
    "entrego em qualquer lugar", "entrego no brasil todo",
    "envio para qualquer estado", "pago o frete", "transportadora",
    "envio por transportadora", "mando pelos correios",
    "pix antes", "transferencia antes", "deposito antes",
    "pix adiantado", "sinal pelo pix",
    "sem tempo para visita", "nao tenho tempo de mostrar",
    "trato apenas por mensagem", "nao atendo ligacao",
    "so mensagem", "whatsapp apenas",
    "heranca", "inventario", "falecimento",
    "divorcio", "divisao de bens",
]

# Media brasileira: ~15.000 km/ano
KM_MEDIO_ANO = 15_000


def _normalizar(texto):
    texto = texto.lower().strip()
    return "".join(
        c for c in unicodedata.normalize("NFD", texto)
        if unicodedata.category(c) != "Mn"
    )


def _detectar_sinais_texto(titulo, descricao=""):
    texto_completo = _normalizar(titulo + " " + descricao)
    sinais = []
    for expressao in PALAVRAS_GOLPE:
        if _normalizar(expressao) in texto_completo:
            sinais.append({
                "tipo": "texto",
                "sinal": "Expressao suspeita: '" + expressao + "'",
                "peso": -20,
            })
            if len(sinais) >= 2:
                break
    if len(titulo.strip()) < 12:
        sinais.append({
            "tipo": "texto",
            "sinal": "Titulo muito curto -- informacoes insuficientes",
            "peso": -10,
        })
    return sinais


def _detectar_sinais_preco(preco_anuncio, preco_fipe):
    sinais = []
    if preco_fipe <= 0:
        return sinais

    desconto_pct = ((preco_fipe - preco_anuncio) / preco_fipe) * 100

    if desconto_pct >= 50:
        sinais.append({
            "tipo": "preco",
            "sinal": "Preco " + str(round(desconto_pct)) + "% abaixo da FIPE -- desconto impossivel para transacao legitima",
            "peso": -60,
        })
    elif desconto_pct >= 35:
        sinais.append({
            "tipo": "preco",
            "sinal": "Preco " + str(round(desconto_pct)) + "% abaixo da FIPE -- fora do padrao de mercado",
            "peso": -35,
        })
    elif desconto_pct >= 25:
        sinais.append({
            "tipo": "preco",
            "sinal": "Preco " + str(round(desconto_pct)) + "% abaixo da FIPE -- acima do desconto tipico de urgencia (10-24%)",
            "peso": -15,
        })

    # Preco redondo com desconto alto
    preco_str = str(preco_anuncio)
    zeros_finais = len(preco_str) - len(preco_str.rstrip("0"))
    if zeros_finais >= 3 and desconto_pct > 20:
        sinais.append({
            "tipo": "preco",
            "sinal": "Preco redondo com desconto alto -- padrao frequente em anuncios de golpe",
            "peso": -10,
        })

    return sinais


def _extrair_km_numero(km_str):
    if not km_str:
        return 0
    km_str = str(km_str).lower().replace(".", "").replace(",", "")
    if "mil" in km_str:
        try:
            return int(float(re.search(r"[\d]+", km_str).group()) * 1000)
        except Exception:
            return 0
    nums = re.findall(r"\d+", km_str)
    return int(nums[0]) if nums else 0


def _detectar_km_suspeito(km_str, ano_str):
    """
    Detecta KM anormalmente baixo para a idade do veiculo.
    Media brasileira: ~15.000 km/ano.
    Menos de 30% da media esperada = possivel adulteracao de odometro.
    """
    sinais = []

    km = _extrair_km_numero(km_str)
    if km <= 0:
        return sinais

    try:
        ano = int(str(ano_str)[:4])
        if ano < 1990 or ano > 2026:
            return sinais
    except (ValueError, TypeError):
        return sinais

    idade_anos = datetime.date.today().year - ano
    if idade_anos <= 0:
        return sinais

    km_esperado = idade_anos * KM_MEDIO_ANO
    pct = (km / km_esperado) * 100

    if pct < 20:
        sinais.append({
            "tipo": "km",
            "sinal": (
                "KM muito suspeito: " + str(km) + " km em carro de " +
                str(idade_anos) + " anos (esperado ~" + str(km_esperado) +
                " km). Possivel adulteracao de odometro."
            ),
            "peso": -25,
        })
    elif pct < 30:
        sinais.append({
            "tipo": "km",
            "sinal": (
                "KM baixo para o ano: " + str(km) + " km em " +
                str(idade_anos) + " anos (esperado ~" + str(km_esperado) +
                " km). Verificar historico de manutencao."
            ),
            "peso": -10,
        })

    return sinais


def _detectar_sinais_fotos(num_fotos):
    sinais = []
    if num_fotos == 0:
        sinais.append({
            "tipo": "foto",
            "sinal": "Sem nenhuma foto -- altamente suspeito",
            "peso": -30,
        })
    elif num_fotos == 1:
        sinais.append({
            "tipo": "foto",
            "sinal": "Apenas 1 foto -- vendedor legitimo costuma mostrar mais",
            "peso": -15,
        })
    elif num_fotos == 2:
        sinais.append({
            "tipo": "foto",
            "sinal": "Poucas fotos (2) -- solicite mais antes de visitar",
            "peso": -5,
        })
    elif num_fotos >= 5:
        sinais.append({
            "tipo": "foto",
            "sinal": str(num_fotos) + " fotos -- boa transparencia do vendedor",
            "peso": 8,
        })
    elif num_fotos >= 4:
        sinais.append({
            "tipo": "foto",
            "sinal": str(num_fotos) + " fotos -- quantidade adequada",
            "peso": 4,
        })
    return sinais


# -- Funcao principal ---------------------------------------------------------

def calcular_score_confiabilidade(anuncio, preco_fipe=0, verbose=True):
    """
    Calcula o Score de Confiabilidade de um anuncio (0-100).

    Parametros:
      anuncio    -> dicionario do anuncio coletado pelo scraper
      preco_fipe -> preco FIPE em reais (0 se nao disponivel)
      verbose    -> se True, imprime resultado no console

    Retorna dicionario com:
      fraude_score          -> inteiro 0 a 100
      fraude_classificacao  -> "CONFIAVEL" | "SUSPEITO" | "PROVAVEL GOLPE"
      fraude_sinais         -> lista de sinais detectados
      fraude_recomendacao   -> o que fazer com o anuncio
    """
    score = 100
    todos_sinais = []

    todos_sinais.extend(_detectar_sinais_preco(anuncio.get("preco", 0), preco_fipe))
    todos_sinais.extend(_detectar_sinais_texto(
        anuncio.get("titulo", ""),
        anuncio.get("descricao", ""),
    ))
    todos_sinais.extend(_detectar_km_suspeito(
        anuncio.get("km", ""),
        anuncio.get("ano", ""),
    ))

    fotos = anuncio.get("fotos", [])
    if isinstance(fotos, list):
        num_fotos = len(fotos)
    elif anuncio.get("foto") and str(anuncio.get("foto", "")).startswith("http"):
        num_fotos = 1
    else:
        num_fotos = 0

    todos_sinais.extend(_detectar_sinais_fotos(num_fotos))

    for sinal in todos_sinais:
        score += sinal["peso"]

    score = max(0, min(100, score))

    if score >= 80:
        classificacao = "CONFIAVEL"
        emoji = "[VERDE]"
        recomendacao = "Prosseguir com analise normalmente"
    elif score >= 50:
        classificacao = "SUSPEITO"
        emoji = "[AMARELO]"
        recomendacao = "Incluir no relatorio com alerta -- verificar antes de contatar"
    else:
        classificacao = "PROVAVEL GOLPE"
        emoji = "[VERMELHO]"
        recomendacao = "Descartar automaticamente"

    if verbose:
        print("   Confiabilidade: " + emoji + " " + classificacao + " (score " + str(score) + "/100)")
        for s in todos_sinais:
            if s["peso"] < 0:
                print("      ALERTA: " + s["sinal"] + " (" + str(s["peso"]) + " pts)")
            else:
                print("      OK: " + s["sinal"] + " (+" + str(s["peso"]) + " pts)")

    return {
        "fraude_score":         score,
        "fraude_classificacao": classificacao,
        "fraude_sinais":        todos_sinais,
        "fraude_recomendacao":  recomendacao,
    }


def desconto_fipe_seguro(desconto_pct):
    """
    Reavalia o desconto FIPE considerando o risco de golpe.
    Desconto alto nao e bom sinal -- e sinal de alerta.
    """
    if desconto_pct >= 35:
        return {"badge": str(round(desconto_pct)) + "% abaixo FIPE -- INVESTIGAR", "risco": "alto"}
    elif desconto_pct >= 25:
        return {"badge": str(round(desconto_pct)) + "% abaixo FIPE -- verificar", "risco": "medio"}
    elif desconto_pct >= 10:
        return {"badge": str(round(desconto_pct)) + "% abaixo FIPE -- bom negocio", "risco": "baixo"}
    elif desconto_pct >= 0:
        return {"badge": "Preco justo", "risco": "baixo"}
    else:
        return {"badge": str(round(abs(desconto_pct))) + "% acima FIPE", "risco": "baixo"}


# -- Testes -------------------------------------------------------------------
if __name__ == "__main__":

    print("=" * 55)
    print("TESTE 1 -- Anuncio tipico de golpe")
    print("=" * 55)
    golpe = {
        "titulo": "Toyota Hilux 2022 CD SRX",
        "preco": 55000,
        "foto": "https://img.olx.com.br/foto.jpg",
        "descricao": "Vendo urgente, estou em viagem de trabalho no exterior. Trato apenas por mensagem, entrego em qualquer lugar do Brasil via transportadora. Pix antes para reservar.",
        "km": "22.000 km",
        "ano": "2022",
    }
    r1 = calcular_score_confiabilidade(golpe, preco_fipe=210000)
    print("   RESULTADO: " + r1["fraude_classificacao"] + " -- score " + str(r1["fraude_score"]) + "/100")

    print()
    print("=" * 55)
    print("TESTE 2 -- Anuncio legitimo com bom desconto")
    print("=" * 55)
    legit = {
        "titulo": "Honda Civic EXL 2020 Automatico",
        "preco": 78000,
        "fotos": ["f1.jpg", "f2.jpg", "f3.jpg", "f4.jpg", "f5.jpg"],
        "descricao": "Carro em otimo estado, unico dono, todas as revisoes feitas na concessionaria. Aceito visita e test drive.",
        "km": "48.000 km",
        "ano": "2020",
    }
    r2 = calcular_score_confiabilidade(legit, preco_fipe=95000)
    print("   RESULTADO: " + r2["fraude_classificacao"] + " -- score " + str(r2["fraude_score"]) + "/100")

    print()
    print("=" * 55)
    print("TESTE 3 -- Suspeito (desconto alto, sem texto de golpe)")
    print("=" * 55)
    suspeito = {
        "titulo": "Hilux SRV 2021",
        "preco": 120000,
        "foto": "https://img.olx.com.br/foto.jpg",
        "descricao": "Preciso vender rapido.",
        "km": "35.000 km",
        "ano": "2021",
    }
    r3 = calcular_score_confiabilidade(suspeito, preco_fipe=200000)
    print("   RESULTADO: " + r3["fraude_classificacao"] + " -- score " + str(r3["fraude_score"]) + "/100")

    print()
    print("=" * 55)
    print("TESTE 4 -- KM adulterado (2015 com 8.000 km)")
    print("=" * 55)
    km_adulterado = {
        "titulo": "Toyota Corolla XEi 2015 Automatico",
        "preco": 72000,
        "fotos": ["f1.jpg", "f2.jpg", "f3.jpg", "f4.jpg"],
        "descricao": "Carro de garagem, pouco rodado, unico dono.",
        "km": "8.000 km",
        "ano": "2015",
    }
    r4 = calcular_score_confiabilidade(km_adulterado, preco_fipe=75000)
    print("   RESULTADO: " + r4["fraude_classificacao"] + " -- score " + str(r4["fraude_score"]) + "/100")
