"""Renova a validade das tabelas de ibge_cafe_teste (modo Sandbox: validade máxima < 60 dias).

Empurra a data de expiração de cada tabela para hoje + 59 dias. Não mexe nos dados.
Uso: python scripts/renovar_validade_teste.py [tabela ...]   (sem argumentos: todas as tabelas do conjunto)
"""
import sys
from datetime import datetime, timedelta, timezone

from google.cloud import bigquery

P, TE = 'embrapa-cafe', 'ibge_cafe_teste'
cli = bigquery.Client(project=P, location='southamerica-east1')
nomes = sys.argv[1:] or [t.table_id for t in cli.list_tables(f'{P}.{TE}')]
novo = datetime.now(timezone.utc) + timedelta(days=59)
for n in nomes:
    t = cli.get_table(f'{P}.{TE}.{n}')
    antes = t.expires
    t.expires = novo
    t = cli.update_table(t, ['expires'])
    print(f'{n}: expirava {antes:%d/%m/%Y}, agora expira {t.expires:%d/%m/%Y}')
