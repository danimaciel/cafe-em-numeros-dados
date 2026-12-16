"""Coleta, por município, os recortes do Censo Agropecuário 2017 usados no perfil de quem dirige
estabelecimentos com café (aba Produtores da página).

Grava em dados/site_fixos/:
  censo2017_6955_menos50pes.csv
      Tabela 6955: estabelecimentos com menos de 50 pés de café (cod_mun, estab_arabica_menos50, estab_canephora_menos50, ..._familiar)
  censo2017_6883_cafe_atividade_principal.csv
      Tabela 6883, grupo e classe de atividade "Cultivo de café" (café como atividade principal):
      cod_mun, estab_cafe_total, estab_cafe_mulheres, estab_cafe_homens
  censo2017_6768_lavouras_permanentes.csv.gz
      Tabela 6768, grupo de atividade "Produção de lavouras permanentes": estabelecimentos por sexo e
      classe de idade de quem dirige (cod_mun, classe_idade, Homens, Mulheres, Total)

O Censo 2017 não publica idade cruzada com o café. A página estima a idade de quem dirige estabelecimentos
de café aplicando, em cada município e para cada sexo, a distribuição etária das lavouras permanentes
(6768) aos estabelecimentos com café como atividade principal (6883).

Usa a API de agregados do IBGE (servicodados.ibge.gov.br), um pedido por UF.
Símbolos: "-" é zero; "X" (sigilo) e ".." ficam zero e são contados no aviso final.

Uso: python scripts/coletar_censo_cafe.py
"""
import gzip
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

API = "https://servicodados.ibge.gov.br/api/v3/agregados"
CAB = {"User-Agent": "painel-cafe-em-numeros (atualizacao de dados publicos)"}
UFS = [11, 12, 13, 14, 15, 16, 17, 21, 22, 23, 24, 25, 26, 27, 28, 29, 31, 32, 33, 35, 41, 42, 43, 50, 51, 52, 53]
IDADES = {"46435": "Total", "112044": "Menor de 25 anos", "112045": "De 25 a menos de 35 anos",
          "112046": "De 35 a menos de 45 anos", "112047": "De 45 a menos de 55 anos",
          "112048": "De 55 a menos de 65 anos", "46436": "De 65 a menos de 75 anos", "46438": "De 75 anos e mais"}
BR_6883 = (136604, 14297)  # conferido no SIDRA em 15/12/2026
BR_MENOS50 = (37733, 5701)  # 6955, estabelecimentos com menos de 50 pés: arábica, canephora (conferido em 15/12/2026)
sigilo = 0


def pedir(url, tentativas=4):
    espera = 10
    for i in range(tentativas):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=CAB), timeout=240) as r:
                return json.load(r)
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            erro = e
        if i < tentativas - 1:
            time.sleep(espera)
            espera *= 2
    raise RuntimeError(f"IBGE fora do ar: {erro} ({url})")


def num(v):
    global sigilo
    if v is None or v == "-":
        return 0
    if v.isdigit():
        return int(v)
    sigilo += 1
    return 0


def tabela_6883(uf):
    url = (f"{API}/6883/periodos/2017/variaveis/9587?localidades=N6[N3[{uf}]]"
           "&classificacao=829[46302]|222[110087]|12564[41145,112634,112635]|12440[112888]")
    out = {}
    nome = {"41145": "t", "112634": "h", "112635": "m"}
    for res in pedir(url)[0]["resultados"]:
        sx = nome[list(res["classificacoes"][2]["categoria"])[0]]
        for s in res["series"]:
            out.setdefault(s["localidade"]["id"], {})[sx] = num(s["serie"]["2017"])
    return out


def tabela_6768(uf):
    url = (f"{API}/6768/periodos/2017/variaveis/183?localidades=N6[N3[{uf}]]"
           "&classificacao=829[46302]|346[41149]|12566[112643,112644]|12517[111521]|12551[" + ",".join(IDADES) + "]")
    out = {}
    for res in pedir(url)[0]["resultados"]:
        cl = res["classificacoes"]
        sx = "Homens" if list(cl[2]["categoria"])[0] == "112643" else "Mulheres"
        ida = IDADES[list(cl[4]["categoria"])[0]]
        for s in res["series"]:
            out.setdefault((s["localidade"]["id"], ida), {})[sx] = num(s["serie"]["2017"])
    return out


def tabela_6955_menos50(uf):
    url = (f"{API}/6955/periodos/2017/variaveis/10081?localidades=N6[N3[{uf}]]"
           "&classificacao=829[46302,46304]|227[111647,111648]|218[46502]|12517[113601]")
    out = {}
    for res in pedir(url)[0]["resultados"]:
        esp = "a" if list(res["classificacoes"][1]["categoria"])[0] == "111647" else "c"
        if list(res["classificacoes"][0]["categoria"])[0] == "46304":  # agricultura familiar
            esp += "f"
        for s in res["series"]:
            out.setdefault(s["localidade"]["id"], {})[esp] = num(s["serie"]["2017"])
    return out


def main():
    raiz = Path(__file__).resolve().parent.parent / "dados" / "site_fixos"
    c, p, pq = {}, {}, {}
    for uf in UFS:
        pq.update(tabela_6955_menos50(uf))
        c.update(tabela_6883(uf))
        p.update(tabela_6768(uf))
        print(f"UF {uf}: ok")
    linhas = sorted((int(k), v.get("t", 0), v.get("m", 0), v.get("h", 0)) for k, v in c.items() if v.get("t", 0) > 0)
    tt, tm = sum(x[1] for x in linhas), sum(x[2] for x in linhas)
    if (tt, tm) != BR_6883:
        sys.exit(f"6883 não bate com o Brasil: {tt}/{tm} em vez de {BR_6883}. Nada foi gravado.")
    (raiz / "censo2017_6883_cafe_atividade_principal.csv").write_text(
        "cod_mun,estab_cafe_total,estab_cafe_mulheres,estab_cafe_homens\n"
        + "".join(f"{a},{b},{m},{h}\n" for a, b, m, h in linhas), encoding="utf-8")
    ordem = list(IDADES.values())
    with gzip.open(raiz / "censo2017_6768_lavouras_permanentes.csv.gz", "wt", encoding="utf-8") as f:
        f.write("cod_mun,classe_idade,Homens,Mulheres,Total\n")
        for (mun, ida), v in sorted(p.items(), key=lambda kv: (int(kv[0][0]), ordem.index(kv[0][1]))):
            h, m = v.get("Homens", 0), v.get("Mulheres", 0)
            if h or m:
                f.write(f"{mun},{ida},{h},{m},{h + m}\n")
    lq = sorted((int(k), v.get("a", 0), v.get("c", 0), v.get("af", 0), v.get("cf", 0)) for k, v in pq.items() if v.get("a", 0) or v.get("c", 0))
    qa, qc = sum(x[1] for x in lq), sum(x[2] for x in lq)
    if (qa, qc) != BR_MENOS50:
        sys.exit(f"6955 (menos de 50 pés) não bate com o Brasil: {qa}/{qc} em vez de {BR_MENOS50}.")
    (raiz / "censo2017_6955_menos50pes.csv").write_text(
        "cod_mun,estab_arabica_menos50,estab_canephora_menos50,estab_arabica_menos50_familiar,estab_canephora_menos50_familiar\n"
        + "".join(f"{a},{b},{d},{e},{g}\n" for a, b, d, e, g in lq), encoding="utf-8")
    print(f"6955 menos de 50 pés: {len(lq)} municípios, arábica {qa}, canephora {qc}, "
          f"familiar {sum(x[3] for x in lq)} / {sum(x[4] for x in lq)}")
    print(f"6883: {len(linhas)} municípios, {tt} estabelecimentos, {tm} dirigidos por mulheres")
    print(f"6768 lavouras permanentes: {len({k[0] for k in p})} municípios; valores em sigilo: {sigilo}")


if __name__ == "__main__":
    main()
