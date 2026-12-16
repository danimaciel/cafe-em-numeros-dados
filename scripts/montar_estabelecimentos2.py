"""estabelecimentos2 (aba Estabelecimentos do Data Studio) com os estabelecimentos com menos de 50 pés somados.

Mesmas colunas e nomes; valores = Tabela 6955 com 50 pés ou mais + com menos de 50 pés (por espécie e agricultura
familiar). Valores antigos (só 50 pés ou mais) ficam em <coluna>_antigo. Municípios que só têm estabelecimentos com
menos de 50 pés ganham linha nova. Total Brasil: 307.795.
Saída: dados/looker_produtores/estabelecimentos2_corrigida.csv.gz
"""
from pathlib import Path

import pandas as pd

R = Path(__file__).resolve().parent.parent
d = pd.read_csv(R / 'dados/looker_produtores/atual/estabelecimentos2.csv.gz', dtype={'cod_mun': str})
q = pd.read_csv(R / 'dados/site_fixos/censo2017_6955_menos50pes.csv', dtype={'cod_mun': str}).set_index('cod_mun')
mun = pd.read_csv(R / 'dados/site_fixos/municipios.csv', dtype={'cod_mun': str}).set_index('cod_mun')
reg = d.dropna(subset=['estado', 'regiao']).drop_duplicates('estado').set_index('estado').regiao

num = [c for c in d.columns if c not in ('cod_mun', 'municipio', 'estado', 'municipio_nome', 'regiao')]
for c in num:
    d[c + '_antigo'] = d[c]
novos = [k for k in q.index if k not in set(d.cod_mun)]
if novos:
    extra = pd.DataFrame({'cod_mun': novos, 'municipio_nome': [mun.nome[k] for k in novos], 'estado': [mun.sigla_uf[k] for k in novos]})
    extra['municipio'] = extra.municipio_nome + ' - ' + extra.estado
    extra['regiao'] = extra.estado.map(reg)
    d = pd.concat([d, extra], ignore_index=True)
    print('municípios acrescentados:', len(novos))
for c in ['estab_total_arabica', 'estab_total_conilon', 'estab_familiar_arabica', 'estab_familiar_conilon',
          'estab_nao_familiar_arabica', 'estab_nao_familiar_conilon']:
    d[c] = d[c].fillna(0)
qq = q.reindex(d.cod_mun).fillna(0).reset_index(drop=True)
d['estab_total_arabica'] += qq.estab_arabica_menos50
d['estab_total_conilon'] += qq.estab_canephora_menos50
d['estab_familiar_arabica'] += qq.estab_arabica_menos50_familiar
d['estab_familiar_conilon'] += qq.estab_canephora_menos50_familiar
d['estab_nao_familiar_arabica'] += qq.estab_arabica_menos50 - qq.estab_arabica_menos50_familiar
d['estab_nao_familiar_conilon'] += qq.estab_canephora_menos50 - qq.estab_canephora_menos50_familiar
d['estabelecimentos_arabica'] = d.estab_total_arabica
d['estabelecimentos_conilon'] = d.estab_total_conilon
d['estabelecimentos_cafe_total'] = d.estab_total_arabica + d.estab_total_conilon
d['estabelecimentos_familiar'] = d.estab_familiar_arabica + d.estab_familiar_conilon
d['estabelecimentos_nao_familiar'] = d.estab_nao_familiar_arabica + d.estab_nao_familiar_conilon
t = d.estabelecimentos_cafe_total
d['pct_familiar'] = (d.estabelecimentos_familiar / t).where(t > 0, d.pct_familiar_antigo)
d['pct_nao_familiar'] = (d.estabelecimentos_nao_familiar / t).where(t > 0, d.pct_nao_familiar_antigo)
d['estab_cafe_50mais_pes'] = d.estabelecimentos_cafe_total_antigo.fillna(0)
d['estab_cafe_menos50_pes'] = qq.estab_arabica_menos50 + qq.estab_canephora_menos50
d.to_csv(R / 'dados/looker_produtores/estabelecimentos2_corrigida.csv.gz', index=False)
print(len(d), 'linhas;', int(t.sum()), 'estab.;', int(d.estabelecimentos_arabica.sum()), 'arábica;',
      int(d.estabelecimentos_conilon.sum()), 'canephora;', int(d.estabelecimentos_familiar.sum()), 'familiar',
      f'({d.estabelecimentos_familiar.sum() / t.sum():.2%})')
assert int(t.sum()) == 307795
