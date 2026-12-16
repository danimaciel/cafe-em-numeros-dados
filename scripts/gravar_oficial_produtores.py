"""Troca as duas tabelas oficiais da aba Produtores (ibge_cafe) pelas versões corrigidas ("só rótulos").

1. Backup: copia cada tabela oficial para ibge_cafe_teste.<tabela>_backup_AAAAMMDD (e já há cópia em
   dados/looker_produtores/atual/ no repositório, que não expira).
2. Grava dados/looker_produtores/<tabela>_corrigida.csv.gz em ibge_cafe.<tabela>: mesmas colunas, na mesma ordem,
   com os valores corrigidos, mais as colunas novas no fim (<nome>_antigo e as da _v2).
3. Confere o número de linhas; se não bater, devolve o backup.

Precisa de faturamento ativo no projeto e da conta de serviço com Editor de dados no ibge_cafe.
Só roda com GRAVAR_TABELA_REAL=sim (autorização da Daniela, 15/12/2026).
"""
import os
import sys
from datetime import datetime

import pandas as pd
from google.cloud import bigquery

if os.environ.get('GRAVAR_TABELA_REAL') != 'sim':
    sys.exit('GRAVAR_TABELA_REAL != sim: nada gravado.')
P, OF, TE, LOC = 'embrapa-cafe', 'ibge_cafe', 'ibge_cafe_teste', 'southamerica-east1'
cli = bigquery.Client(project=P, location=LOC)
for t in os.environ.get('TABELAS', 'cafe_socio_prod_municipio cafe_idade_genero_long').split():
    oficial = f'{P}.{OF}.{t}'
    bk = f'{P}.{TE}.{t}_backup_{datetime.now():%Y%m%d_%H%M}'
    cli.copy_table(oficial, bk, job_config=bigquery.CopyJobConfig(write_disposition='WRITE_TRUNCATE')).result()
    print('backup', bk, cli.get_table(bk).num_rows, 'linhas')
    base = list(cli.get_table(oficial).schema)
    d = pd.read_csv(f'dados/looker_produtores/{t}_corrigida.csv.gz')
    nomes = [c.name for c in base]
    esq = base + [bigquery.SchemaField(c, 'INTEGER' if c in ('cod_mun', 'tem_cafe') else 'FLOAT') for c in d.columns if c not in nomes]
    for c in esq:
        if c.field_type == 'STRING':
            d[c.name] = d[c.name].astype('string')
        elif c.field_type == 'INTEGER':
            d[c.name] = pd.to_numeric(d[c.name]).round().astype('Int64')
        else:
            d[c.name] = pd.to_numeric(d[c.name]).astype('float64')
    cfg = bigquery.LoadJobConfig(schema=esq, write_disposition='WRITE_TRUNCATE')
    cli.load_table_from_dataframe(d[[c.name for c in esq]], oficial, job_config=cfg, location=LOC).result()
    n = cli.get_table(oficial).num_rows
    print(oficial, n, 'linhas; expira:', cli.get_table(oficial).expires)
    if n != len(d):
        cli.copy_table(bk, oficial, job_config=bigquery.CopyJobConfig(write_disposition='WRITE_TRUNCATE')).result()
        sys.exit(f'{t}: {n} linhas gravadas, esperado {len(d)}. Backup devolvido.')
