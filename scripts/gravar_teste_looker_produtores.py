"""Grava as versões novas das tabelas da aba Produtores no dataset de TESTE (ibge_cafe_teste.<tabela>_v2).

Esquema = o da tabela oficial (mesmos nomes e tipos, na mesma ordem) + as colunas novas no fim.
Não toca em ibge_cafe (Daniela autorizou gravar no teste em 15/12/2026). As tabelas de teste expiram com o dataset (59 dias, modo Sandbox).
"""
import pandas as pd
from google.cloud import bigquery

P, OF, TE, LOC = 'embrapa-cafe', 'ibge_cafe', 'ibge_cafe_teste', 'southamerica-east1'
cli = bigquery.Client(project=P, location=LOC)
for t in ['cafe_socio_prod_municipio', 'cafe_idade_genero_long']:
    base = list(cli.get_table(f'{P}.{OF}.{t}').schema)
    d = pd.read_csv(f'dados/looker_produtores/{t}_v2.csv.gz')
    nomes = [c.name for c in base]
    novos = [bigquery.SchemaField(c, 'INTEGER' if c in ('cod_mun', 'tem_cafe') else 'FLOAT') for c in d.columns if c not in nomes]
    esq = base + novos
    for c in esq:
        if c.field_type == 'STRING':
            d[c.name] = d[c.name].astype('string')
        elif c.field_type == 'INTEGER':
            d[c.name] = pd.to_numeric(d[c.name]).round().astype('Int64')
        else:
            d[c.name] = pd.to_numeric(d[c.name]).astype('float64')
    dest = f'{P}.{TE}.{t}_v2'
    cfg = bigquery.LoadJobConfig(schema=esq, write_disposition='WRITE_TRUNCATE')
    cli.load_table_from_dataframe(d[[c.name for c in esq]], dest, job_config=cfg, location=LOC).result()
    n = cli.get_table(dest).num_rows
    print(dest, n, 'linhas', '(colunas novas:', ', '.join(c.name for c in novos) + ')')
    assert n == len(d)
