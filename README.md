# 🚗 CarRadar

Agente de busca e monitoramento de carros usados na OLX.
Compara com a tabela FIPE, identifica oportunidades de revenda
e alerta quando o preço de um anúncio favorito cai.

## Arquivos
- scraper.py   → busca anúncios na OLX
- fipe.py      → consulta preço de referência na API FIPE
- database.py  → salva e consulta dados no SQLite
- agent.py     → orquestra tudo + análise com Claude
- app.py       → interface Streamlit para o cliente
- alertas.py   → monitora favoritos e envia alertas

## Como rodar
pip install -r requirements.txt
streamlit run app.py

## Variáveis de ambiente
ANTHROPIC_API_KEY = sua chave Claude
EMAIL_REMETENTE   = email para alertas
EMAIL_SENHA       = senha do email
