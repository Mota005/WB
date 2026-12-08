#!/usr/bin/env python3
"""Gera o RDF de enriquecimento (só biblioteca standard).

Estrutura esperada, ao lado deste script:
  csv/  PopulacaoResidente-2017-2019.csv e DensidadePopulacional-2017-2019.csv
  rdf/  wikidata-municipios.ttl (os ficheiros gerados também ficam aqui)
Executar: python3 converter_enriquecimento.py
"""
import csv
import re
from decimal import Decimal
from pathlib import Path

AQUI = Path(__file__).resolve().parent
CSV = AQUI / 'csv'
RDF = AQUI / 'rdf'
INE = 'https://www.ine.pt/ine/json_indicador/pindica.jsp?op=2&varcd={}&lang=PT'
PREFIXOS = """@prefix ws: <https://w3id.org/ws-megsi-g7/> .
@prefix wd: <http://www.wikidata.org/entity/> .
@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix dct: <http://purl.org/dc/terms/> .
@prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
"""


def ficheiro(pasta, padrao):
    achados = sorted(pasta.glob(padrao))
    if len(achados) != 1:
        raise SystemExit(f'Esperava 1 ficheiro {padrao}, encontrei {len(achados)} em {pasta}')
    return achados[0]


def ler_csv(padrao, coluna):
    dados = {}
    with ficheiro(CSV, padrao).open(encoding='utf-8-sig', newline='') as f:
        for r in csv.DictReader(f, delimiter=';'):
            chave = (r['ANO'], r['CODIGOINE'].zfill(4))
            if chave in dados:
                raise SystemExit(f'Linha repetida: {chave}')
            Decimal(r[coluna])  # falha se não for número
            dados[chave] = r
    if len(dados) != 924:
        raise SystemExit(f'{padrao}: esperadas 924 linhas, há {len(dados)}')
    return dados


def main():
    texto = ficheiro(RDF, 'wikidata-municipios*.ttl').read_text(encoding='utf-8')
    pares = re.findall(r'^wd:(Q\d+) wdt:P6324 "(\d{4})"', texto, re.M)
    ligacoes = {codigo: q for q, codigo in pares}
    if len(pares) != 308 or len(ligacoes) != 308:
        raise SystemExit(f'Esperava 308 ligações únicas, há {len(ligacoes)}')

    pop = ler_csv('PopulacaoResidente*.csv', 'POPULACAO_RESIDENTE')
    den = ler_csv('DensidadePopulacional*.csv', 'DENSIDADE_POP_HAB_KM2')
    if pop.keys() != den.keys() or {c for _, c in pop} != set(ligacoes):
        raise SystemExit('Os códigos INE não coincidem entre os três ficheiros')

    out = [PREFIXOS]
    for codigo, q in sorted(ligacoes.items()):
        out.append(f'<https://w3id.org/ws-megsi-g7/municipio/{codigo}> owl:sameAs wd:{q} .')
    (RDF / 'ligacoes-wikidata.ttl').write_text('\n'.join(out) + '\n', encoding='utf-8')

    base = 'https://w3id.org/ws-megsi-g7/'
    # Um ficheiro por indicador do INE: (nome, dados, coluna, propriedade, etiqueta, tipo, código)
    indicadores = [
        ('populacao', 'populacao-residente-2017-2019.ttl', pop, 'POPULACAO_RESIDENTE',
         'populacao_residente', 'População residente', 'integer', '0008273'),
        ('densidade', 'densidade-populacional-2017-2019.ttl', den, 'DENSIDADE_POP_HAB_KM2',
         'densidade_populacional', 'Densidade populacional (hab./km²)', 'decimal', '0008337'),
    ]
    for nome, destino, dados, coluna, prop, etiqueta, tipo, varcd in indicadores:
        uri = f'{base}indicador/demografia/{prop}'
        out = [PREFIXOS,
               'ws:RegistoDemografico a rdfs:Class ; rdfs:label "Registo demográfico"@pt .',
               f'<{uri}> a rdf:Property ; rdfs:label "{etiqueta}"@pt ; '
               f'rdfs:range xsd:{tipo} ; dct:source <{INE.format(varcd)}> .']
        for (ano, codigo) in sorted(dados):
            out.append(
                f'<{base}registo/{nome}/{ano}/{codigo}> a ws:RegistoDemografico ;\n'
                f'    ws:municipio <{base}municipio/{codigo}> ;\n'
                f'    ws:ano "{ano}"^^xsd:gYear ;\n'
                f'    <{uri}> "{dados[ano, codigo][coluna]}"^^xsd:{tipo} .')
        (RDF / destino).write_text('\n'.join(out) + '\n', encoding='utf-8')
    print('OK: ligações Wikidata, população e densidade gerados em', RDF)

if __name__ == '__main__':
    main()
