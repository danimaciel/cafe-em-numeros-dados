"""Monta versões das duas tabelas da aba Produtores do Looker com colunas novas (base de 307.795 estabelecimentos com café).

Parte da cópia exata das tabelas do BigQuery (dados/looker_produtores/atual/, baixada pelo workflow
baixar_tabelas_produtores.yml, só leitura). Nenhuma coluna existente muda: só se acrescentam colunas no fim,
para que o Looker continue com os mesmos filtros, gráficos e campos calculados depois de "Editar conexão".

Mesmos números da página nova (scripts/exportar_site.py) e do Atlas de Mulheres do Café:
  estabelecimentos com café = 6955 com 50 pés ou mais + com menos de 50 pés (teto; quem tem as duas espécies conta duas vezes)
  dirigidos por mulheres (est.) = estabelecimentos x proporção de mulheres que dirigem no município (6768), .5 para cima,
                                  por espécie e por faixa de pés, como o Looker já fazia
  dirigentes por idade e sexo (est.) = perfil 6768 do município (todas as atividades) aplicado ao total com café
  pessoas ocupadas (est.) = Atlas, 08_populacao_ocupada, recorte 2b teto

Saída: dados/looker_produtores/cafe_socio_prod_municipio_v2.csv.gz e cafe_idade_genero_long_v2.csv.gz
"""
import difflib
import math
import unicodedata
from pathlib import Path

import pandas as pd

R = Path(__file__).resolve().parent.parent
F = R / 'dados' / 'site_fixos'
A = R / 'dados' / 'looker_produtores' / 'atual'
S = R / 'dados' / 'looker_produtores'

FAIXA = {'Menor de 25 anos': 'Menor de 25 anos', 'De 25 a menos de 35 anos': '25 a 35 anos',
         'De 35 a menos de 45 anos': '35 a 45 anos', 'De 45 a menos de 55 anos': '45 a 55 anos',
         'De 55 a menos de 65 anos': '55 a 65 anos', 'De 65 a menos de 75 anos': '65 a 75 anos',
         'De 75 anos e mais': '75 anos e mais'}
COL_IDADE = {'Menor de 25 anos': 'menor_25', '25 a 35 anos': 'idade_25_35', '35 a 45 anos': 'idade_35_45',
             '45 a 55 anos': 'idade_45_55', '55 a 65 anos': 'idade_55_65', '65 a 75 anos': 'idade_65_75',
             '75 anos e mais': 'idade_75_mais'}


def norm(x):
    return unicodedata.normalize('NFKD', str(x)).encode('ascii', 'ignore').decode().lower() \
        .replace("'", '').replace('-', ' ').strip()


def r5(x):  # arredonda .5 para cima, como o Looker e a página
    return int(math.floor(x + 0.5))


def codigos(tab, mun):
    """Código IBGE de cada linha municipal da tabela do BigQuery (nome + UF; nomes antigos pelo mais parecido na UF)."""
    mun = mun.assign(k=mun.sigla_uf + '|' + mun.nome.map(norm))
    k = tab.uf.astype('string').fillna('') + '|' + tab.municipio.map(norm)
    cod = k.map(dict(zip(mun.k, mun.cod_mun)))
    usados = set(cod.dropna())
    for i in tab.index[cod.isna() & tab.uf.notna()]:
        cand = mun[(mun.sigla_uf == tab.uf[i]) & ~mun.cod_mun.isin(usados)]
        b = difflib.get_close_matches(norm(tab.municipio[i]), cand.nome.map(norm).tolist(), 1, 0.5)
        if b:
            c = cand.cod_mun[cand.nome.map(norm) == b[0]].iloc[0]
            cod[i] = c
            usados.add(c)
            print(f'  nome antigo: {tab.uf[i]} {tab.municipio[i]} -> {cand.nome[cand.cod_mun == c].iloc[0]}')
    return cod


def main():
    soc = pd.read_csv(A / 'cafe_socio_prod_municipio.csv.gz', dtype={'uf': 'string', 'municipio': 'string', 'regiao': 'string'})
    lon = pd.read_csv(A / 'cafe_idade_genero_long.csv.gz', dtype={'uf': 'string', 'municipio': 'string', 'regiao': 'string',
                                                                    'faixa_etaria': 'string', 'sexo': 'string'})
    mun = pd.read_csv(F / 'municipios.csv')

    e = pd.read_csv(F / 'censo2017_6955_estabelecimentos.csv').set_index('cod_mun')
    q = pd.read_csv(F / 'censo2017_6955_menos50pes.csv').set_index('cod_mun')
    c = pd.read_csv(F / 'censo2017_6768_produtores.csv.gz')
    po = pd.read_csv(F / 'atlas_populacao_ocupada_cafe_municipio.csv').set_index('cod_mun')
    T = c[c.classe_idade == 'Total'].set_index('cod_mun')
    c = c[c.classe_idade != 'Total'].assign(faixa=lambda d: d.classe_idade.map(FAIXA))

    # ---- novas colunas por município
    todos = sorted(set(e.index[e.estabelecimentos_cafe_total > 0]) | set(q.index[(q.estab_arabica_menos50 + q.estab_canephora_menos50) > 0]))
    n = []
    for k in todos:
        a50 = int(e.estabelecimentos_arabica.get(k, 0)); c50 = int(e.estabelecimentos_conilon.get(k, 0))
        aq = int(q.estab_arabica_menos50.get(k, 0)); cq = int(q.estab_canephora_menos50.get(k, 0))
        tot = a50 + c50 + aq + cq
        t = T.loc[k] if k in T.index else None
        pm = t.Mulheres / t.Total if t is not None and t.Total else 0
        wa, wc, qa, qc = r5(pm * a50), r5(pm * c50), r5(pm * aq), r5(pm * cq)
        f = tot / t.Total if t is not None and t.Total else 0
        g = c[c.cod_mun == k].set_index('faixa')
        lin = dict(cod_mun=k,
                   estab_cafe_50mais_pes=a50 + c50, estab_cafe_menos50_pes=aq + cq, estab_cafe_todos=tot,
                   estab_arabica_todos=a50 + aq, estab_conilon_todos=c50 + cq,
                   dirig_mulheres_est=wa + wc + qa + qc, dirig_homens_est=tot - (wa + wc + qa + qc),
                   dirig_mulheres_arabica_est=wa + qa, dirig_mulheres_conilon_est=wc + qc,
                   pct_dirig_mulheres_est=pm)
        mh = tot - (wa + wc + qa + qc)
        for fx, col in COL_IDADE.items():
            hh = float(g.Homens.get(fx, 0)) * mh / t.Homens if t is not None and t.Homens else 0
            mm = float(g.Mulheres.get(fx, 0)) * (wa + wc + qa + qc) / t.Mulheres if t is not None and t.Mulheres else 0
            lin['dirig_' + col + '_est'] = hh + mm
        if k in po.index:
            lin['ocupadas_mulheres_est'] = round(float(po.m_todos_teto[k]), 2)
            lin['ocupados_homens_est'] = round(float(po.h_todos_teto[k]), 2)
            lin['ocupados_total_est'] = round(lin['ocupadas_mulheres_est'] + lin['ocupados_homens_est'], 2)
        lin['tem_cafe'] = 1
        n.append(lin)
    n = pd.DataFrame(n).set_index('cod_mun')

    # ---- cafe_socio_prod_municipio: todas as colunas originais + novas no fim
    soc['cod_mun'] = codigos(soc, mun).astype('Int64')
    faltam = [k for k in n.index if k not in set(soc.cod_mun.dropna())]
    if faltam:  # município com café que não estava na tabela: acrescenta linha (colunas antigas vazias)
        m = mun.set_index('cod_mun')
        reg = soc.dropna(subset=['uf', 'regiao']).drop_duplicates('uf').set_index('uf').regiao
        extra = pd.DataFrame([dict(uf=m.sigla_uf[k], municipio=m.nome[k], regiao=reg.get(m.sigla_uf[k]), cod_mun=k) for k in faltam])
        print('  municípios com café acrescentados:', extra[['uf', 'municipio']].values.tolist())
        soc = pd.concat([soc, extra], ignore_index=True)
    v2 = soc.join(n, on='cod_mun')
    v2['tem_cafe'] = v2.tem_cafe.fillna(0).astype(int)
    v2.loc[v2.uf.isna(), 'tem_cafe'] = pd.NA  # linhas de UF, como na tabela original
    v2.to_csv(S / 'cafe_socio_prod_municipio_v2.csv.gz', index=False)

    # ---- cafe_idade_genero_long: todas as colunas originais + dirigentes estimados (perfil 6768 x total com café)
    cod = codigos(lon.drop_duplicates(['uf', 'municipio']).reset_index(drop=True), mun)
    chave = dict(zip(zip(*[lon.drop_duplicates(['uf', 'municipio']).reset_index(drop=True)[x] for x in ('uf', 'municipio')]), cod))
    lon['cod_mun'] = [chave.get((u, m)) for u, m in zip(lon.uf, lon.municipio)]
    lon['cod_mun'] = lon.cod_mun.astype('Int64')
    cx = c.melt(id_vars=['cod_mun', 'faixa'], value_vars=['Homens', 'Mulheres'], var_name='sexo', value_name='n6768')
    # Por sexo: cada faixa recebe a parte dela no total estimado daquele sexo (dirig_mulheres_est / dirig_homens_est),
    # para que pizza e barras somem exatamente o que os cartões mostram (42.162 e 265.633).
    tsx = T[['Homens', 'Mulheres']].stack().rename('t6768')
    tsx.index.names = ['cod_mun', 'sexo']
    alvo = n[['dirig_homens_est', 'dirig_mulheres_est']].rename(columns={'dirig_homens_est': 'Homens', 'dirig_mulheres_est': 'Mulheres'}).stack().rename('alvo')
    alvo.index.names = ['cod_mun', 'sexo']
    cx = cx.join(tsx, on=['cod_mun', 'sexo']).join(alvo, on=['cod_mun', 'sexo']).join(n.estab_cafe_todos, on='cod_mun')
    cx['dirigentes_est'] = (cx.n6768 * cx.alvo / cx.t6768).where(cx.t6768 > 0, 0)
    cx = cx.dropna(subset=['estab_cafe_todos'])
    lv2 = lon.merge(cx[['cod_mun', 'faixa', 'sexo', 'dirigentes_est', 'estab_cafe_todos']],
                    left_on=['cod_mun', 'faixa_etaria', 'sexo'], right_on=['cod_mun', 'faixa', 'sexo'], how='left').drop(columns='faixa')
    novos = cx[~cx.cod_mun.isin(set(lon.cod_mun.dropna()))]
    if len(novos):
        m = mun.set_index('cod_mun')
        reg = soc.dropna(subset=['uf', 'regiao']).drop_duplicates('uf').set_index('uf').regiao
        novos = novos.assign(uf=novos.cod_mun.map(m.sigla_uf), municipio=novos.cod_mun.map(m.nome),
                             faixa_etaria=novos.faixa).drop(columns=['faixa', 'n6768', 't6768', 'alvo'])
        novos['regiao'] = novos.uf.map(reg)
        lv2 = pd.concat([lv2, novos], ignore_index=True)
    lv2['tem_cafe'] = lv2.estab_cafe_todos.gt(0).astype(int)
    lv2.loc[lv2.uf.isna(), 'tem_cafe'] = pd.NA
    lv2.to_csv(S / 'cafe_idade_genero_long_v2.csv.gz', index=False)

    # ---- conferência
    br = v2[v2.uf.notna()]
    print('socio v2:', len(soc), 'linhas;', int(br.estab_cafe_todos.sum()), 'estab. com café;',
          int(br.dirig_mulheres_est.sum()), 'dirigidos por mulheres;', int(br.dirig_homens_est.sum()), 'por homens;',
          round(br.ocupadas_mulheres_est.sum()), 'mulheres ocupadas;', round(br.ocupados_homens_est.sum()), 'homens ocupados')
    print('  índice de envelhecimento:', round((br.dirig_idade_65_75_est.sum() + br.dirig_idade_75_mais_est.sum()) / br.dirig_menor_25_est.sum(), 1))
    print('long v2:', len(lv2), 'linhas; dirigentes', round(lv2.dirigentes_est.sum()),
          lv2.groupby('sexo').dirigentes_est.sum().round().to_dict())
    assert int(br.estab_cafe_todos.sum()) == 307795 and int(br.dirig_mulheres_est.sum()) == 42162


if __name__ == '__main__':
    main()


# ---------------------------------------------------------------- versão "só rótulos"
def corrigida():
    """Mesmas colunas e nomes das tabelas oficiais, com os valores corrigidos NAS colunas que o Looker já usa.

    O Looker não precisa trocar campo, filtro nem fórmula: só os títulos dos cartões. Os valores antigos ficam
    em colunas <nome>_antigo (nada se perde) e as colunas novas da _v2 seguem no fim.
    Municípios sem café passam a ter 0 em quem dirige (antes tinham todos os estabelecimentos agropecuários).
    """
    v = pd.read_csv(S / 'cafe_socio_prod_municipio_v2.csv.gz', dtype={'uf': 'string', 'municipio': 'string', 'regiao': 'string'})
    mun = v.uf.notna()
    troca = {'estabelecimentos_cafe_total': 'estab_cafe_todos', 'estabelecimentos_arabica': 'estab_arabica_todos',
             'estabelecimentos_conilon': 'estab_conilon_todos', 'mulheres': 'dirig_mulheres_est',
             'homens': 'dirig_homens_est', 'total_genero': 'estab_cafe_todos', 'total_idade': 'estab_cafe_todos',
             **{c: f'dirig_{c}_est' for c in COL_IDADE.values()}}
    calc = ['pct_estab_arabica', 'pct_estab_conilon', 'pct_mulheres', 'pct_homens', 'pct_menor_35', 'pct_65_mais',
            'indice_envelhecimento', 'producao_por_estabelecimento', 'valor_por_estabelecimento_mil_reais']
    for c in list(troca) + calc:
        if c not in v.columns or f'{c}_antigo' in v.columns:
            continue
        v[f'{c}_antigo'] = v[c]
    for c, n in troca.items():
        v.loc[mun, c] = v.loc[mun, n].fillna(0)
    t = v.estabelecimentos_cafe_total
    dv = lambda a, b: (a / b).where(b > 0)
    v.loc[mun, 'pct_estab_arabica'] = dv(v.estabelecimentos_arabica, t).fillna(0)
    v.loc[mun, 'pct_estab_conilon'] = dv(v.estabelecimentos_conilon, t).fillna(0)
    v.loc[mun, 'pct_mulheres'] = dv(v.mulheres, t)
    v.loc[mun, 'pct_homens'] = dv(v.homens, t)
    v.loc[mun, 'pct_menor_35'] = dv(v.menor_25 + v.idade_25_35, t)
    v.loc[mun, 'pct_65_mais'] = dv(v.idade_65_75 + v.idade_75_mais, t)
    v.loc[mun, 'indice_envelhecimento'] = dv(v.idade_65_75 + v.idade_75_mais, v.menor_25)
    v.loc[mun, 'producao_por_estabelecimento'] = dv(v.quantidade_produzida_t, t)
    v.loc[mun, 'valor_por_estabelecimento_mil_reais'] = dv(v.valor_producao_mil_reais, t)
    v.to_csv(S / 'cafe_socio_prod_municipio_corrigida.csv.gz', index=False)

    l = pd.read_csv(S / 'cafe_idade_genero_long_v2.csv.gz', dtype={'uf': 'string', 'municipio': 'string', 'regiao': 'string',
                                                                    'faixa_etaria': 'string', 'sexo': 'string'})
    e = v[mun].set_index('cod_mun')[['estabelecimentos_arabica', 'estabelecimentos_conilon']]
    m = l.uf.notna()
    for c in ['valor', 'estabelecimentos_cafe_total', 'estabelecimentos_arabica', 'estabelecimentos_conilon']:
        l[f'{c}_antigo'] = l[c]
    l.loc[m, 'valor'] = l.loc[m, 'dirigentes_est'].fillna(0)
    l.loc[m, 'estabelecimentos_cafe_total'] = l.loc[m, 'estab_cafe_todos'].fillna(0)
    l.loc[m, 'estabelecimentos_arabica'] = l.loc[m, 'cod_mun'].map(e.estabelecimentos_arabica).fillna(0)
    l.loc[m, 'estabelecimentos_conilon'] = l.loc[m, 'cod_mun'].map(e.estabelecimentos_conilon).fillna(0)
    l.to_csv(S / 'cafe_idade_genero_long_corrigida.csv.gz', index=False)

    b = v[mun]
    print('corrigida socio:', len(v), 'linhas;', int(b.estabelecimentos_cafe_total.sum()), 'estab.;', int(b.mulheres.sum()), 'mulheres;',
          int(b.homens.sum()), 'homens; filtro antigo pega', int(((b.pct_estab_arabica > 0) | (b.pct_estab_conilon > 0)).sum()), 'municípios;',
          'índice', round((b.idade_65_75.sum() + b.idade_75_mais.sum()) / b.menor_25.sum(), 1))
    print('corrigida long:', len(l), 'linhas; valor', l.groupby('sexo').valor.sum().round().to_dict())
    assert int(b.estabelecimentos_cafe_total.sum()) == 307795 and int(b.mulheres.sum()) == 42162


if __name__ == '__main__':
    import sys
    if 'corrigida' in sys.argv:
        corrigida()
