"""
=============================================================================
scraper.py — CarRadar (v3 — compatível com Streamlit)
=============================================================================
"""

import json
import time
import re
import threading
from datetime import datetime

from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout


ESTADOS_OLX = {
    "pa": "pa-para", "sp": "sp-sao-paulo", "rj": "rj-rio-de-janeiro",
    "mg": "mg-minas-gerais", "ba": "ba-bahia", "am": "am-amazonas",
    "ce": "ce-ceara", "go": "go-goias", "pe": "pe-pernambuco",
    "pr": "pr-parana", "rs": "rs-rio-grande-do-sul", "sc": "sc-santa-catarina",
    "df": "df-distrito-federal",
}


def montar_url(busca: str, estado: str = "pa", preco_min: int = 0,
               preco_max: int = 0, pagina: int = 1) -> str:
    estado_slug = ESTADOS_OLX.get(estado.lower(), "pa-para")
    base = f"https://www.olx.com.br/autos-e-pecas/carros-vans-e-utilitarios/{estado_slug}"
    params = []
    if busca:         params.append(f"q={busca.replace(' ', '+')}")
    if preco_min > 0: params.append(f"ps={preco_min}")
    if preco_max > 0: params.append(f"pe={preco_max}")
    if pagina > 1:    params.append(f"o={pagina}")
    return base + ("?" + "&".join(params) if params else "")


def extrair_next_data(html: str) -> dict:
    match = re.search(
        r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>',
        html, re.DOTALL
    )
    if not match:
        return {}
    try:
        return json.loads(match.group(1))
    except Exception:
        return {}


def encontrar_ads(next_data: dict) -> list:
    """Encontra a lista de anúncios no JSON do __NEXT_DATA__."""
    caminhos = [
        ["props", "pageProps", "ads"],
        ["props", "pageProps", "initialProps", "ads"],
        ["props", "pageProps", "listingProps", "ads"],
        ["props", "pageProps", "data", "ads"],
    ]
    for caminho in caminhos:
        obj = next_data
        for chave in caminho:
            obj = obj.get(chave) if isinstance(obj, dict) else None
        if isinstance(obj, list) and obj and isinstance(obj[0], dict):
            print(f"   ✓ Anúncios em: {' > '.join(caminho)}")
            return obj

    # Busca recursiva
    def buscar(obj, prof=0):
        if prof > 8: return None
        if isinstance(obj, list) and len(obj) > 3:
            if all(isinstance(i, dict) for i in obj[:3]):
                chaves = set(obj[0].keys())
                if "subject" in chaves or "title" in chaves or "price" in chaves:
                    return obj
        if isinstance(obj, dict):
            for v in obj.values():
                r = buscar(v, prof + 1)
                if r: return r
        if isinstance(obj, list):
            for item in obj:
                r = buscar(item, prof + 1)
                if r: return r
        return None

    resultado = buscar(next_data)
    if resultado:
        print(f"   ✓ Anúncios via busca recursiva ({len(resultado)} itens)")
        return resultado
    return []


def parsear_anuncio(ad: dict) -> dict | None:
    """Extrai campos de um anúncio com tolerância a variações de estrutura."""
    try:
        preco_str = ad.get("price") or ad.get("priceValue") or "0"
        if isinstance(preco_str, (int, float)):
            preco_num, preco_exib = int(preco_str), f"R$ {int(preco_str):,}"
        else:
            preco_num = int(re.sub(r"[^\d]", "", str(preco_str)) or "0")
            preco_exib = str(preco_str)

        location = ad.get("location") or {}
        if isinstance(location, str):
            cidade, estado_uf = location, ""
        else:
            cidade = location.get("municipality") or location.get("city") or ""
            estado_uf = location.get("uf") or location.get("state") or ""

        params = {}
        for p in (ad.get("params") or []):
            if isinstance(p, dict):
                label = (p.get("label") or p.get("key") or "").lower()
                value = p.get("value") or p.get("val") or ""
                if label: params[label] = str(value)

        images = ad.get("images") or ad.get("photos") or []
        fotos = []
        for img in images:
            if isinstance(img, dict):
                candidata = (
                    img.get("original") or img.get("url") or
                    img.get("thumbnail") or img.get("src") or ""
                )
            elif isinstance(img, str):
                candidata = img
            else:
                continue
            if candidata and str(candidata).startswith("http"):
                fotos.append(str(candidata))
            if len(fotos) >= 5:
                break

        foto = fotos[0] if fotos else ""

        # Descrição do anúncio (útil para detecção de golpe)
        descricao = str(
            ad.get("body") or ad.get("description") or
            ad.get("desc") or ad.get("bodyText") or ""
        ).strip()

        # Tipo de vendedor: OLX marca profissionais como "pro" ou "professionalAd"
        account = ad.get("account") or {}
        tipo_vendedor = (
            account.get("type") or
            account.get("accountType") or
            ad.get("accountType") or
            ("pro" if ad.get("professionalAd") else "") or
            ""
        ).lower()

        anuncio = {
            "id":            str(ad.get("listId") or ad.get("id") or ad.get("adId") or ""),
            "titulo":        str(ad.get("subject") or ad.get("title") or "").strip(),
            "preco":         preco_num,
            "preco_exib":    preco_exib,
            "url":           str(ad.get("url") or ad.get("link") or ""),
            "cidade":        cidade,
            "estado":        estado_uf,
            "data_pub":      str(ad.get("date") or ad.get("listTime") or ""),
            "foto":          foto,
            "fotos":         fotos,
            "descricao":     descricao,
            "ano":           params.get("ano") or params.get("year") or "",
            "km":            params.get("quilometragem") or params.get("km") or params.get("mileage") or "",
            "cambio":        params.get("câmbio") or params.get("cambio") or "",
            "cor":           params.get("cor") or params.get("color") or "",
            "tipo_vendedor": tipo_vendedor,
            "coletado_em":   datetime.now().isoformat(),
        }
        return anuncio if anuncio["titulo"] and anuncio["preco"] > 0 else None
    except Exception:
        return None


def _executar_playwright(busca, estado, preco_min, preco_max, max_paginas, delay, resultado_container):
    """
    Executa o Playwright numa thread separada.

    IMPORTANTE: O Playwright não funciona dentro do event loop do Streamlit.
    Rodando numa thread independente, evitamos esse conflito.
    """
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=True,
                args=["--no-sandbox", "--disable-blink-features=AutomationControlled"]
            )
            context = browser.new_context(
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/124.0.0.0 Safari/537.36"
                ),
                viewport={"width": 1280, "height": 800},
                locale="pt-BR",
            )
            page = context.new_page()
            page.add_init_script(
                "Object.defineProperty(navigator, 'webdriver', {get: () => undefined});"
            )

            for pagina in range(1, max_paginas + 1):
                url = montar_url(busca, estado, preco_min, preco_max, pagina)
                print(f"\n📄 Página {pagina}: {url}")

                try:
                    page.goto(url, wait_until="domcontentloaded", timeout=30000)
                    time.sleep(2)
                    html = page.content()

                    next_data = extrair_next_data(html)
                    if not next_data:
                        print("   ⚠️  __NEXT_DATA__ não encontrado")
                        break

                    ads_raw = encontrar_ads(next_data)
                    print(f"   📋 {len(ads_raw)} itens encontrados")

                    ok = 0
                    for ad in ads_raw:
                        anuncio = parsear_anuncio(ad)
                        if anuncio:
                            resultado_container.append(anuncio)
                            ok += 1
                    print(f"   ✅ {ok} anúncios válidos")

                    total_pages = (
                        next_data.get("props", {})
                        .get("pageProps", {})
                        .get("totalPages", 1)
                    )
                    if pagina >= total_pages:
                        break
                    if pagina < max_paginas:
                        time.sleep(delay)

                except PlaywrightTimeout:
                    print(f"   ⚠️  Timeout na página {pagina}")
                    break
                except Exception as e:
                    print(f"   ⚠️  Erro: {e}")
                    break

            browser.close()
    except Exception as e:
        print(f"   ❌ Erro crítico no Playwright: {e}")


def buscar_carros(
    busca: str,
    estado: str = "pa",
    preco_min: int = 0,
    preco_max: int = 0,
    max_paginas: int = 3,
    delay: float = 2.0,
) -> list[dict]:
    """
    Busca carros na OLX usando Playwright em thread separada.
    Compatível com Streamlit, scripts e notebooks.
    """
    todos_anuncios: list[dict] = []

    print(f"\n🔍 Buscando: '{busca}' | Estado: {estado.upper()} | "
          f"Preço: R${preco_min:,} - R${preco_max:,}")
    print("─" * 55)

    # Executa o Playwright numa thread separada para compatibilidade com Streamlit
    thread = threading.Thread(
        target=_executar_playwright,
        args=(busca, estado, preco_min, preco_max, max_paginas, delay, todos_anuncios),
        daemon=True,
    )
    thread.start()
    thread.join(timeout=120)  # Aguarda até 2 minutos

    if thread.is_alive():
        print("   ⚠️  Timeout — scraping demorou mais de 2 minutos")

    print(f"\n✅ Total coletado: {len(todos_anuncios)} anúncios")
    return todos_anuncios


if __name__ == "__main__":
    resultados = buscar_carros(busca="civic", estado="pa", preco_max=80000, max_paginas=1)

    print(f"\n📊 Primeiros 3 resultados:")
    for i, a in enumerate(resultados[:3], 1):
        print(f"\n[{i}] {a['titulo']}")
        print(f"    💰 {a['preco_exib']} | 📅 {a['ano']} | 🛣️  {a['km']}")
        print(f"    📍 {a['cidade']}/{a['estado']}")
        print(f"    🔗 {a['url'][:70]}")
