"""
=============================================================================
fipe.py — CarRadar
=============================================================================
Consulta a tabela FIPE para obter o preço de referência de um veículo.

O QUE É A TABELA FIPE?
  A FIPE (Fundação Instituto de Pesquisas Econômicas) publica mensalmente
  uma tabela com o valor de mercado de veículos usados no Brasil.
  É a referência oficial usada por seguradoras, despachantes e compradores.
  Um carro sendo vendido abaixo da FIPE = possível oportunidade de revenda.

API USADA:
  https://parallelum.com.br/fipe/api/v1/
  - Gratuita, sem chave de API
  - Mantida pela comunidade, muito estável
  - Documentação: https://deividfortuna.github.io/fipe/

FLUXO PARA CONSULTAR UM CARRO:
  1. Listar marcas → obter código da marca (ex: Honda = 26)
  2. Listar modelos da marca → obter código do modelo (ex: Civic = 429)
  3. Listar anos disponíveis → obter código do ano (ex: 2020 = "2020-1")
  4. Consultar preço FIPE para marca + modelo + ano

COMO USAR:
  from fipe import consultar_fipe, buscar_marca, buscar_modelo

  # Busca direta por texto
  preco = consultar_fipe("honda", "civic", 2020)

  # Ou usando os utilitários de busca
  marca = buscar_marca("honda")           # → {"codigo": "26", "nome": "Honda"}
  modelo = buscar_modelo("26", "civic")   # → {"codigo": "429", "nome": "Civic"}
=============================================================================
"""

import requests
import time
from functools import lru_cache


# ── URL base da API FIPE ──────────────────────────────────────────────────────
FIPE_BASE = "https://parallelum.com.br/fipe/api/v1/carros"

HEADERS = {
    "User-Agent": "CarRadar/1.0",
    "Accept": "application/json",
}

# Cache in-memory para não repetir chamadas à API na mesma execução
_cache_marcas: list[dict] | None = None
_cache_modelos: dict[str, list[dict]] = {}   # {codigo_marca: [modelos]}
_cache_anos: dict[str, list[dict]] = {}       # {"marca/modelo": [anos]}
_cache_preco: dict[str, dict] = {}            # {"marca/modelo/ano": preco_data}


def _get(url: str, delay: float = 0.5) -> list | dict | None:
    """
    Faz GET na API FIPE com retry e delay para evitar rate-limit 429.
    """
    for tentativa in range(3):
        try:
            time.sleep(delay)
            resp = requests.get(url, headers=HEADERS, timeout=10)
            if resp.status_code == 429:
                wait = 2 ** (tentativa + 1)  # 2s, 4s, 8s
                print(f"   ⏳ FIPE rate limit — aguardando {wait}s...")
                time.sleep(wait)
                continue
            resp.raise_for_status()
            return resp.json()
        except requests.exceptions.RequestException as e:
            if tentativa < 2:
                time.sleep(2)
                continue
            print(f"⚠️  Erro na API FIPE ({url}): {e}")
            return None


def listar_marcas() -> list[dict]:
    """
    Retorna todas as marcas de carros disponíveis na FIPE.

    Exemplo de retorno:
      [
        {"codigo": "26", "nome": "Honda"},
        {"codigo": "59", "nome": "Toyota"},
        ...
      ]
    """
    global _cache_marcas
    if _cache_marcas is None:
        _cache_marcas = _get(f"{FIPE_BASE}/marcas") or []
    return _cache_marcas


def buscar_marca(nome: str) -> dict | None:
    """
    Busca uma marca pelo nome (busca parcial, case-insensitive).

    Exemplos:
      buscar_marca("honda")   → {"codigo": "26", "nome": "Honda"}
      buscar_marca("vw")      → {"codigo": "59", "nome": "VW - VolksWagen"}
      buscar_marca("gm")      → {"codigo": "23", "nome": "GM - Chevrolet"}

    Retorna None se não encontrar.
    """
    nome_lower = nome.lower()
    marcas = listar_marcas()

    # Busca exata primeiro
    for m in marcas:
        if m["nome"].lower() == nome_lower:
            return m

    # Busca parcial
    for m in marcas:
        if nome_lower in m["nome"].lower():
            return m

    return None


def listar_modelos(codigo_marca: str) -> list[dict]:
    """
    Retorna todos os modelos de uma marca específica (com cache).
    """
    if codigo_marca in _cache_modelos:
        return _cache_modelos[codigo_marca]
    dados = _get(f"{FIPE_BASE}/marcas/{codigo_marca}/modelos")
    resultado = dados.get("modelos", []) if dados else []
    _cache_modelos[codigo_marca] = resultado
    return resultado


def buscar_modelo(codigo_marca: str, nome_modelo: str) -> dict | None:
    """
    Busca um modelo dentro de uma marca pelo nome (busca parcial).

    Exemplos:
      buscar_modelo("26", "civic")    → {"codigo": 429, "nome": "Civic"}
      buscar_modelo("26", "fit")      → {"codigo": 438, "nome": "Fit"}
      buscar_modelo("59", "corolla")  → {"codigo": 771, "nome": "Corolla XEi"}

    Retorna None se não encontrar.
    """
    nome_lower = nome_modelo.lower()
    modelos = listar_modelos(codigo_marca)

    # Busca exata primeiro
    for m in modelos:
        if m["nome"].lower() == nome_lower:
            return m

    # Busca parcial — retorna o primeiro match
    for m in modelos:
        if nome_lower in m["nome"].lower():
            return m

    return None


def listar_anos(codigo_marca: str, codigo_modelo: int | str) -> list[dict]:
    """
    Retorna os anos disponíveis para um modelo específico (com cache).
    """
    chave = f"{codigo_marca}/{codigo_modelo}"
    if chave in _cache_anos:
        return _cache_anos[chave]
    url = f"{FIPE_BASE}/marcas/{codigo_marca}/modelos/{codigo_modelo}/anos"
    resultado = _get(url) or []
    _cache_anos[chave] = resultado
    return resultado


def consultar_preco_fipe(
    codigo_marca: str,
    codigo_modelo: int | str,
    codigo_ano: str
) -> dict | None:
    """
    Consulta o preço FIPE para uma combinação específica de marca/modelo/ano (com cache).
    """
    chave = f"{codigo_marca}/{codigo_modelo}/{codigo_ano}"
    if chave in _cache_preco:
        return _cache_preco[chave]
    url = (f"{FIPE_BASE}/marcas/{codigo_marca}"
           f"/modelos/{codigo_modelo}/anos/{codigo_ano}")
    resultado = _get(url)
    if resultado:
        _cache_preco[chave] = resultado
    return resultado


def valor_fipe_para_numero(valor_str: str) -> int:
    """
    Converte o valor FIPE de string para inteiro.

    Exemplos:
      "R$ 92.611,00"  → 92611
      "R$ 145.000,00" → 145000
    """
    import re
    numeros = re.sub(r"[^\d]", "", valor_str.split(",")[0])
    return int(numeros) if numeros else 0


def consultar_fipe(
    marca: str,
    modelo: str,
    ano: int,
    verbose: bool = True,
) -> dict | None:
    """
    Função principal — consulta o preço FIPE de um carro por texto.

    Parâmetros:
      marca   → nome da marca (ex: "honda", "volkswagen", "toyota")
      modelo  → nome do modelo (ex: "civic", "gol", "corolla")
      ano     → ano do modelo (ex: 2020)
      verbose → se True, imprime o progresso da busca

    Retorna dicionário com os dados FIPE ou None se não encontrar.
    O dicionário retornado inclui campos extras:
      - preco_num   → preço como inteiro (ex: 92611)
      - marca_input → marca informada pelo usuário
      - modelo_input → modelo informado pelo usuário

    Exemplo de uso:
      resultado = consultar_fipe("honda", "civic", 2020)
      if resultado:
          print(f"Preço FIPE: {resultado['Valor']}")
          print(f"Tabela de: {resultado['MesReferencia']}")
    """
    if verbose:
        print(f"\n📊 Consultando FIPE: {marca.title()} {modelo.title()} {ano}")

    # Passo 1: Encontra a marca
    m = buscar_marca(marca)
    if not m:
        if verbose:
            print(f"   ❌ Marca '{marca}' não encontrada na tabela FIPE")
        return None
    if verbose:
        print(f"   ✓ Marca: {m['nome']} (código: {m['codigo']})")

    # Passo 2: Encontra o modelo
    mod = buscar_modelo(m["codigo"], modelo)
    if not mod:
        if verbose:
            print(f"   ❌ Modelo '{modelo}' não encontrado para {m['nome']}")
        return None
    if verbose:
        print(f"   ✓ Modelo: {mod['nome']} (código: {mod['codigo']})")

    # Passo 3: Encontra o ano
    anos = listar_anos(m["codigo"], mod["codigo"])
    codigo_ano = None
    for a in anos:
        # O ano fica no formato "2020-1", "2020-3", etc.
        ano_num = a["codigo"].split("-")[0]
        if ano_num == str(ano):
            codigo_ano = a["codigo"]
            break

    # Se nao encontrou o ano exato, pega o mais proximo disponivel
    MAX_GAP_ANOS = 3  # se a diferenca for maior, FIPE fica inutilizavel
    if not codigo_ano and anos:
        anos_disponiveis = sorted(
            [a for a in anos if a["codigo"].split("-")[0].isdigit()],
            key=lambda a: abs(int(a["codigo"].split("-")[0]) - ano)
        )
        if anos_disponiveis:
            melhor = anos_disponiveis[0]
            ano_encontrado = melhor["codigo"].split("-")[0]
            gap = abs(int(ano_encontrado) - ano)
            if gap > MAX_GAP_ANOS:
                if verbose:
                    print(f"   ⚠️  Ano {ano} nao encontrado na FIPE (mais proximo: {ano_encontrado}, gap de {gap} anos — muito impreciso, ignorando)")
                return None
            codigo_ano = melhor["codigo"]
            if verbose:
                print(f"   ⚠️  Ano {ano} nao encontrado — usando {ano_encontrado} (gap: {gap} ano(s))")

    if not codigo_ano:
        if verbose:
            print(f"   ❌ Nenhum ano disponível para este modelo")
        return None

    # Passo 4: Consulta o preço
    preco_data = consultar_preco_fipe(m["codigo"], mod["codigo"], codigo_ano)
    if not preco_data:
        if verbose:
            print(f"   ❌ Não foi possível obter o preço FIPE")
        return None

    # Adiciona campos extras para facilitar comparação
    preco_data["preco_num"] = valor_fipe_para_numero(preco_data.get("Valor", "0"))
    preco_data["marca_input"] = marca
    preco_data["modelo_input"] = modelo

    if verbose:
        print(f"   ✅ Preço FIPE: {preco_data['Valor']} ({preco_data['MesReferencia']})")

    return preco_data


def calcular_desconto_fipe(preco_anuncio: int, preco_fipe: int) -> dict:
    """
    Calcula se um anúncio está abaixo ou acima da tabela FIPE.

    Parâmetros:
      preco_anuncio → preço do anúncio em reais (int)
      preco_fipe    → preço FIPE em reais (int)

    Retorna dicionário com:
      - diferenca      → valor em R$ (negativo = abaixo da FIPE)
      - percentual     → % de desconto (positivo = desconto, negativo = acima)
      - classificacao  → "ótimo negócio" | "bom negócio" | "preço justo" | "acima da FIPE"

    Exemplo:
      calcular_desconto_fipe(75000, 92611)
      → {"diferenca": -17611, "percentual": 19.0, "classificacao": "ótimo negócio"}
    """
    if preco_fipe <= 0:
        return {"diferenca": 0, "percentual": 0.0, "classificacao": "sem dados FIPE"}

    diferenca = preco_anuncio - preco_fipe
    percentual = round(((preco_fipe - preco_anuncio) / preco_fipe) * 100, 1)

    # Classifica o desconto
    if percentual >= 20:
        classificacao = "🔥 ótimo negócio"
    elif percentual >= 10:
        classificacao = "✅ bom negócio"
    elif percentual >= 0:
        classificacao = "⚖️  preço justo"
    else:
        classificacao = "⬆️  acima da FIPE"

    return {
        "diferenca": diferenca,
        "percentual": percentual,
        "classificacao": classificacao,
    }


# ── Teste rápido ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    # Testa a consulta de um Honda Civic 2020
    resultado = consultar_fipe("honda", "civic", 2020)

    if resultado:
        print(f"\n{'='*50}")
        print(f"Marca:    {resultado['Marca']}")
        print(f"Modelo:   {resultado['Modelo']}")
        print(f"Ano:      {resultado['AnoModelo']}")
        print(f"Valor:    {resultado['Valor']}")
        print(f"Tabela:   {resultado['MesReferencia']}")
        print(f"Cód FIPE: {resultado['CodigoFipe']}")

        # Simula comparação com um anúncio
        preco_anuncio = 75000
        analise = calcular_desconto_fipe(preco_anuncio, resultado["preco_num"])

        print(f"\n📋 Exemplo de comparação:")
        print(f"   Anúncio:     R$ {preco_anuncio:,.0f}")
        print(f"   FIPE:        {resultado['Valor']}")
        print(f"   Diferença:   R$ {abs(analise['diferenca']):,.0f} {'abaixo' if analise['diferenca'] < 0 else 'acima'}")
        print(f"   Desconto:    {analise['percentual']}%")
        print(f"   Avaliação:   {analise['classificacao']}")
