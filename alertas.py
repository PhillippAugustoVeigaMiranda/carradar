"""
=============================================================================
alertas.py — CarRadar
=============================================================================
Sistema de monitoramento e alertas por e-mail.

O QUE ESTE MÓDULO FAZ:
  1. Verifica a watchlist no banco de dados
  2. Para cada anúncio monitorado, verifica se:
     a. O preço caiu desde a última verificação
     b. O preço atingiu o valor-alvo definido pelo cliente
  3. Envia e-mail de alerta quando detecta mudança relevante
  4. Registra o alerta enviado no banco (tabela alertas)

POR QUE E-MAIL E NÃO WHATSAPP?
  - WhatsApp Business API custa ~R$ 0,14/mensagem (mínimo R$15/mês)
  - E-mail via Gmail SMTP é gratuito
  - Transição para WhatsApp é fácil depois — basta trocar a função de envio

CONFIGURAÇÃO:
  Crie um arquivo .env na pasta CarRadar com:
    EMAIL_REMETENTE=carradar@gmail.com
    EMAIL_SENHA=xxxx xxxx xxxx xxxx   ← senha de app do Gmail (não a senha normal)
    EMAIL_DESTINATARIO=cliente@email.com

  Para criar senha de app no Gmail:
    Conta Google → Segurança → Verificação em 2 etapas → Senhas de app

COMO USAR:
  from alertas import verificar_watchlist
  from database import Database

  db = Database()
  alertas_enviados = verificar_watchlist(db)
=============================================================================
"""

import os
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime

from database import Database


# ── Configuração de e-mail via variáveis de ambiente ─────────────────────────
def _config_email() -> dict:
    """
    Lê as configurações de e-mail do ambiente.
    Retorna dict vazio se não configurado (alertas serão apenas logados).
    """
    return {
        "remetente":    os.environ.get("EMAIL_REMETENTE", ""),
        "senha":        os.environ.get("EMAIL_SENHA", ""),
        "destinatario": os.environ.get("EMAIL_DESTINATARIO", ""),
        "smtp_host":    os.environ.get("EMAIL_SMTP_HOST", "smtp.gmail.com"),
        "smtp_port":    int(os.environ.get("EMAIL_SMTP_PORT", "587")),
    }


# ── Funções de envio ──────────────────────────────────────────────────────────

def enviar_email(assunto: str, corpo_html: str, corpo_texto: str = "") -> bool:
    """
    Envia um e-mail via SMTP.

    Usa formato HTML para e-mails mais bonitos no cliente.
    Inclui fallback em texto simples para clientes que não suportam HTML.

    Retorna True se enviou, False se falhou ou não configurado.
    """
    config = _config_email()

    if not all([config["remetente"], config["senha"], config["destinatario"]]):
        print("   ⚠️  E-mail não configurado — alerta logado apenas no console")
        print(f"   📧 Assunto: {assunto}")
        return False

    try:
        # Cria a mensagem com suporte a HTML + texto simples
        msg = MIMEMultipart("alternative")
        msg["Subject"] = assunto
        msg["From"]    = f"CarRadar 🚗 <{config['remetente']}>"
        msg["To"]      = config["destinatario"]

        # Parte texto simples (fallback)
        if corpo_texto:
            msg.attach(MIMEText(corpo_texto, "plain", "utf-8"))

        # Parte HTML (exibida se o cliente suportar)
        msg.attach(MIMEText(corpo_html, "html", "utf-8"))

        # Conecta ao servidor SMTP e envia
        with smtplib.SMTP(config["smtp_host"], config["smtp_port"]) as server:
            server.starttls()  # Criptografia TLS
            server.login(config["remetente"], config["senha"])
            server.sendmail(
                config["remetente"],
                config["destinatario"],
                msg.as_string()
            )

        print(f"   ✅ E-mail enviado: {assunto}")
        return True

    except smtplib.SMTPAuthenticationError:
        print("   ❌ Erro de autenticação SMTP — verifique EMAIL_REMETENTE e EMAIL_SENHA")
        return False
    except Exception as e:
        print(f"   ❌ Erro ao enviar e-mail: {e}")
        return False


def _montar_email_queda(anuncio: dict, preco_anterior: int) -> tuple[str, str]:
    """
    Monta o e-mail de alerta de queda de preço.

    Retorna tupla (assunto, corpo_html).
    """
    queda = preco_anterior - anuncio["preco"]
    pct = round((queda / preco_anterior) * 100, 1)
    desconto_fipe = anuncio.get("desconto_fipe", 0)

    assunto = (
        f"📉 Preço caiu R$ {queda:,}! "
        f"{anuncio['titulo'][:40]}"
    )

    html = f"""
    <html><body style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto;">

    <div style="background: #1a1a2e; color: white; padding: 20px; border-radius: 8px 8px 0 0;">
        <h1 style="margin: 0;">🚗 CarRadar</h1>
        <p style="margin: 5px 0; opacity: 0.8;">Alerta de Queda de Preço</p>
    </div>

    <div style="background: #f8f9fa; padding: 20px; border: 1px solid #dee2e6;">

        <div style="background: #d4edda; border: 1px solid #c3e6cb; border-radius: 6px; padding: 15px; margin-bottom: 20px;">
            <h2 style="color: #155724; margin: 0 0 10px 0;">📉 O preço caiu!</h2>
            <p style="font-size: 24px; font-weight: bold; color: #155724; margin: 0;">
                De R$ {preco_anterior:,} → R$ {anuncio['preco']:,}
            </p>
            <p style="color: #155724; margin: 5px 0 0 0;">
                Redução de R$ {queda:,} ({pct}% de desconto)
            </p>
        </div>

        <h3 style="color: #333;">{anuncio['titulo']}</h3>

        <table style="width: 100%; border-collapse: collapse;">
            <tr>
                <td style="padding: 8px; border-bottom: 1px solid #dee2e6;"><strong>Preço atual</strong></td>
                <td style="padding: 8px; border-bottom: 1px solid #dee2e6; color: #28a745; font-weight: bold;">
                    R$ {anuncio['preco']:,}
                </td>
            </tr>
            <tr>
                <td style="padding: 8px; border-bottom: 1px solid #dee2e6;"><strong>Preço FIPE</strong></td>
                <td style="padding: 8px; border-bottom: 1px solid #dee2e6;">
                    {anuncio.get('preco_fipe_exib', 'N/A')}
                    {'(' + str(desconto_fipe) + '% abaixo)' if desconto_fipe > 0 else ''}
                </td>
            </tr>
            <tr>
                <td style="padding: 8px; border-bottom: 1px solid #dee2e6;"><strong>Ano / KM</strong></td>
                <td style="padding: 8px; border-bottom: 1px solid #dee2e6;">
                    {anuncio.get('ano', '—')} / {anuncio.get('km', '—')}
                </td>
            </tr>
            <tr>
                <td style="padding: 8px;"><strong>Localização</strong></td>
                <td style="padding: 8px;">{anuncio.get('cidade', '—')}/{anuncio.get('estado', '—')}</td>
            </tr>
        </table>

        <div style="text-align: center; margin: 25px 0;">
            <a href="{anuncio['url']}"
               style="background: #007bff; color: white; padding: 12px 30px;
                      text-decoration: none; border-radius: 6px; font-size: 16px;">
                Ver Anúncio na OLX →
            </a>
        </div>

    </div>

    <div style="background: #6c757d; color: white; padding: 10px 20px; border-radius: 0 0 8px 8px; font-size: 12px;">
        CarRadar — {datetime.now().strftime('%d/%m/%Y %H:%M')} |
        Para cancelar alertas, remova da watchlist no app.
    </div>

    </body></html>
    """

    return assunto, html


def _montar_email_preco_alvo(anuncio: dict, preco_alvo: int) -> tuple[str, str]:
    """
    Monta o e-mail de alerta quando o preço atinge o valor-alvo do cliente.
    """
    assunto = (
        f"🎯 Meta atingida! {anuncio['titulo'][:40]} "
        f"por R$ {anuncio['preco']:,}"
    )

    html = f"""
    <html><body style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto;">

    <div style="background: #1a1a2e; color: white; padding: 20px; border-radius: 8px 8px 0 0;">
        <h1 style="margin: 0;">🚗 CarRadar</h1>
        <p style="margin: 5px 0; opacity: 0.8;">Preço-Alvo Atingido!</p>
    </div>

    <div style="background: #f8f9fa; padding: 20px; border: 1px solid #dee2e6;">

        <div style="background: #fff3cd; border: 1px solid #ffc107; border-radius: 6px; padding: 15px; margin-bottom: 20px;">
            <h2 style="color: #856404; margin: 0 0 10px 0;">🎯 Seu preço-alvo foi atingido!</h2>
            <p style="font-size: 20px; color: #856404; margin: 0;">
                Você queria pagar até <strong>R$ {preco_alvo:,}</strong>
                e o carro está <strong>R$ {anuncio['preco']:,}</strong>
            </p>
        </div>

        <h3 style="color: #333;">{anuncio['titulo']}</h3>

        <table style="width: 100%; border-collapse: collapse;">
            <tr>
                <td style="padding: 8px; border-bottom: 1px solid #dee2e6;"><strong>Preço atual</strong></td>
                <td style="padding: 8px; border-bottom: 1px solid #dee2e6; color: #28a745; font-size: 20px; font-weight: bold;">
                    R$ {anuncio['preco']:,}
                </td>
            </tr>
            <tr>
                <td style="padding: 8px; border-bottom: 1px solid #dee2e6;"><strong>Seu preço-alvo</strong></td>
                <td style="padding: 8px; border-bottom: 1px solid #dee2e6;">R$ {preco_alvo:,}</td>
            </tr>
            <tr>
                <td style="padding: 8px; border-bottom: 1px solid #dee2e6;"><strong>Preço FIPE</strong></td>
                <td style="padding: 8px; border-bottom: 1px solid #dee2e6;">{anuncio.get('preco_fipe_exib', 'N/A')}</td>
            </tr>
            <tr>
                <td style="padding: 8px;"><strong>Ano / KM</strong></td>
                <td style="padding: 8px;">{anuncio.get('ano', '—')} / {anuncio.get('km', '—')}</td>
            </tr>
        </table>

        <div style="text-align: center; margin: 25px 0;">
            <a href="{anuncio['url']}"
               style="background: #28a745; color: white; padding: 12px 30px;
                      text-decoration: none; border-radius: 6px; font-size: 16px;">
                🎯 Ver Anúncio Agora →
            </a>
        </div>

    </div>

    <div style="background: #6c757d; color: white; padding: 10px 20px; border-radius: 0 0 8px 8px; font-size: 12px;">
        CarRadar — {datetime.now().strftime('%d/%m/%Y %H:%M')}
    </div>

    </body></html>
    """

    return assunto, html


# ── Verificação da watchlist ──────────────────────────────────────────────────

def verificar_watchlist(db: Database) -> int:
    """
    Verifica todos os anúncios na watchlist e envia alertas quando necessário.

    Esta função é chamada pelo agent.py após cada coleta de anúncios.

    Lógica:
      1. Carrega todos os itens da watchlist
      2. Para cada item, busca o histórico de preços
      3. Se o preço caiu → envia alerta de queda
      4. Se atingiu o preço-alvo → envia alerta de meta atingida

    Retorna número de alertas enviados.
    """
    watchlist = db.listar_watchlist()
    if not watchlist:
        print("   Watchlist vazia — nenhum anúncio para monitorar")
        return 0

    alertas_enviados = 0

    for item in watchlist:
        anuncio_id  = item["id"]
        preco_atual = item["preco"]
        preco_alvo  = item.get("preco_alvo", 0)

        # Busca histórico de preços para detectar queda
        historico = db.historico_de_preco(anuncio_id)

        # Precisa de pelo menos 2 registros para comparar
        if len(historico) >= 2:
            preco_anterior = historico[-2]["preco"]

            # Verifica queda de preço (qualquer redução)
            if preco_atual < preco_anterior:
                print(f"   📉 Queda detectada: {item['titulo'][:40]}")
                print(f"      R$ {preco_anterior:,} → R$ {preco_atual:,}")

                assunto, html = _montar_email_queda(item, preco_anterior)
                enviou = enviar_email(assunto, html)

                # Registra o alerta no banco independente de ter enviado e-mail
                db.registrar_alerta(
                    anuncio_id=anuncio_id,
                    tipo="queda_preco",
                    mensagem=assunto,
                    preco_anterior=preco_anterior,
                    preco_atual=preco_atual,
                    canal="email" if enviou else "console",
                )

                if enviou:
                    alertas_enviados += 1

        # Verifica preço-alvo (apenas se definido e ainda não alertado)
        if preco_alvo > 0 and preco_atual <= preco_alvo:
            # Evita spam: só alerta uma vez por dia para o mesmo anúncio
            ultimo_alerta = item.get("ultimo_alerta", "")
            hoje = datetime.now().strftime("%Y-%m-%d")
            if hoje not in (ultimo_alerta or ""):
                print(f"   🎯 Preço-alvo atingido: {item['titulo'][:40]}")
                print(f"      Alvo: R$ {preco_alvo:,} | Atual: R$ {preco_atual:,}")

                assunto, html = _montar_email_preco_alvo(item, preco_alvo)
                enviou = enviar_email(assunto, html)

                db.registrar_alerta(
                    anuncio_id=anuncio_id,
                    tipo="preco_alvo",
                    mensagem=assunto,
                    preco_anterior=preco_alvo,
                    preco_atual=preco_atual,
                    canal="email" if enviou else "console",
                )

                if enviou:
                    alertas_enviados += 1

    return alertas_enviados


def testar_email() -> bool:
    """
    Envia um e-mail de teste para verificar se a configuração está correta.

    COMO USAR:
      python alertas.py
    """
    html = """
    <html><body style="font-family: Arial, sans-serif; padding: 20px;">
        <h2>✅ CarRadar configurado com sucesso!</h2>
        <p>Os alertas de quedas de preço serão enviados para este endereço.</p>
        <p style="color: #666; font-size: 12px;">
            CarRadar — teste enviado em """ + datetime.now().strftime('%d/%m/%Y %H:%M') + """
        </p>
    </body></html>
    """
    return enviar_email("✅ CarRadar — Teste de configuração", html)


# ── Teste de configuração ─────────────────────────────────────────────────────
if __name__ == "__main__":
    print("🔧 Testando configuração de e-mail...")

    config = _config_email()
    print(f"\nConfiguração atual:")
    print(f"  Remetente:    {config['remetente'] or '❌ não configurado'}")
    print(f"  Senha:        {'✅ configurada' if config['senha'] else '❌ não configurada'}")
    print(f"  Destinatário: {config['destinatario'] or '❌ não configurado'}")

    if all([config["remetente"], config["senha"], config["destinatario"]]):
        print("\n📧 Enviando e-mail de teste...")
        ok = testar_email()
        if ok:
            print("✅ E-mail enviado! Verifique sua caixa de entrada.")
        else:
            print("❌ Falha no envio. Verifique as credenciais.")
    else:
        print("\n⚠️  Configure as variáveis no arquivo .env:")
        print("  EMAIL_REMETENTE=seuemail@gmail.com")
        print("  EMAIL_SENHA=xxxx xxxx xxxx xxxx")
        print("  EMAIL_DESTINATARIO=cliente@email.com")
