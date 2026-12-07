#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Converte os 12 ficheiros originais da DGAL para RDF/Turtle, sem RDF Data Cube.

Colocacao recomendada no repositorio:
    WB/RDF/converter_dados.py
    WB/RDF/dados/                 (12 ficheiros CSV/XLSX originais)
    WB/RDF/convertidos/           (12 ficheiros TTL gerados)

Instalacao:   python -m pip install rdflib
Execucao:     python RDF/converter_dados.py      # na raiz WB
Alternativa:  python converter_dados.py          # dentro de RDF

O script nao modifica o catalogo DCAT-AP e nao inventa valores em falta.
Utiliza apenas a biblioteca externa rdflib; os XLSX sao lidos com bibliotecas
standard do Python (ZIP/XML), sem necessidade de instalar software Excel.
"""

from __future__ import annotations

import argparse
import csv
import io
import re
import sys
import unicodedata
import zipfile
from collections import Counter
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import quote
from xml.etree import ElementTree as ET

from rdflib import Graph, Literal, Namespace, RDF, RDFS, URIRef
from rdflib.namespace import DCTERMS, XSD

# Namespace do projeto: identificador provisorio; o endereco w3id ainda nao
# deve ser descrito como registado/publicado ate se confirmar o registo.
WS = Namespace('https://w3id.org/ws-megsi-g7/')
PROV = Namespace('http://www.w3.org/ns/prov#')

# Cada linha com valores e um registo municipal, NAO uma qb:Observation.
REGISTO = WS['RegistoMunicipal']
MUNICIPIO = WS['municipio']
ANO = WS['ano']
PERIODO = WS['periodo']
CHAVE_FONTE = WS['chaveFonte']

# Ficheiros verificados nos originais e URLs de datasets iguais aos catalogados.
FONTES = {
    'receitas-municipais': {
        'padrao': 'ReceitasMunicipais-{ano}*.csv',
        'formato': 'csv',
        'tipo_valores': 'decimal',
        'dataset': {2017: 'receitas-municipais-2017',
                    2018: 'receitas-municipais-2018-1',
                    2019: 'receitas-municipais-2019'},
        'sufixo_distribuicao': 'csv',
    },
    'despesas-municipais': {
        'padrao': 'DespesasMunicipais-{ano}*.csv',
        'formato': 'csv',
        'tipo_valores': 'decimal',
        'dataset': {2017: 'despesas-municipais-2017',
                    2018: 'despesas-municipais-2018-1',
                    2019: 'despesas-municipais-2019'},
        'sufixo_distribuicao': 'csv',
    },
    'qualidade-gestao-publica': {
        'padrao': 'QualidadeGestaoPublica-{ano}*.xlsx',
        'formato': 'xlsx',
        'tipo_valores': 'decimal',
        'dataset': {2017: 'qualidade-gestao-publica-2017-1',
                    2018: 'qualidade-gestao-publica-2018-1',
                    2019: 'qualidade-gestao-publica-2019'},
        'sufixo_distribuicao': 'xlsx',
    },
    'recursos-humanos': {
        'padrao': 'RecursosHumanos-{ano}*.xlsx',
        'formato': 'xlsx',
        'tipo_valores': 'inteiro',
        'dataset': {2017: 'recursos-humanos-2017',
                    2018: 'recursos-humanos-2018-1',
                    2019: 'recursos-humanos-2019'},
        'sufixo_distribuicao': 'xlsx',
    },
}

# Cabecalhos observados: variam em maiusculas/minusculas e com/sem underscore.
CAMPOS_ESTRUTURAIS = {
    'ldk': 'chave',
    'codigoperiodo': 'periodo',
    'codigoine': 'codigo',
    'dscautarquia': 'nome',
}

XML_NS = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'


def chave_campo(texto: str) -> str:
    """Normaliza identificadores sem alterar os valores dos dados."""
    texto = unicodedata.normalize('NFKD', texto or '')
    texto = ''.join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r'[^a-z0-9]', '', texto.casefold())


def identificador_campo(texto: str) -> str:
    texto = unicodedata.normalize('NFKD', texto or '')
    texto = ''.join(c for c in texto if not unicodedata.combining(c))
    texto = re.sub(r'[^a-zA-Z0-9]+', '_', texto).strip('_').lower()
    if not texto:
        raise ValueError('Existe uma coluna sem identificador utilizavel.')
    return texto


def ler_csv(caminho: Path):
    """Le CSV com ponto-e-virgula; suporta UTF-8 e Windows-1252 originais."""
    dados = caminho.read_bytes()
    try:
        texto = dados.decode('utf-8-sig')
    except UnicodeDecodeError:
        # Os CSV de 2018/2019 apresentam caracteres de varias codificacoes
        # no nome das autarquias. Latin-1 preserva todos os bytes sem perdas;
        # os nomes corretos sao recuperados do XLSX DGAL de 2017 pelo INE.
        texto = dados.decode('latin-1')
    leitor = csv.DictReader(io.StringIO(texto, newline=''), delimiter=';')
    if not leitor.fieldnames:
        raise ValueError(f'CSV sem cabecalhos: {caminho}')
    for numero, linha in enumerate(leitor, start=2):
        if None in linha:  # linha com mais colunas do que o cabecalho
            raise ValueError(f'Linha CSV {numero} tem colunas adicionais: {caminho}')
        yield numero, {str(k).strip(): v for k, v in linha.items() if k is not None}


def indice_excel(ref: str) -> int:
    """Converte A, B, ..., AA numa posicao de coluna baseada em zero."""
    letras = re.match(r'[A-Z]+', ref)
    if letras is None:
        raise ValueError(f'Referencia de celula Excel inesperada: {ref}')
    posicao = 0
    for letra in letras.group(0):
        posicao = posicao * 26 + ord(letra) - ord('A') + 1
    return posicao - 1


def valor_celula(celula, strings_partilhadas):
    tipo = celula.get('t', '')
    valor_xml = celula.find(XML_NS + 'v')
    valor = valor_xml.text if valor_xml is not None else ''
    if tipo == 's':
        return strings_partilhadas[int(valor)] if valor else ''
    if tipo == 'inlineStr':
        return ''.join(t.text or '' for t in celula.iter(XML_NS + 't'))
    if tipo == 'b':
        return 'true' if valor == '1' else 'false'
    return valor or ''


def ler_xlsx(caminho: Path):
    """Le a primeira folha dos XLSX DGAL sem alterar tipos por arredondamento.

    Os ficheiros originais usam uma unica folha e valores pre-calculados.
    A leitura de XLSX por XML e suficiente para esses ficheiros concretos.
    """
    with zipfile.ZipFile(caminho) as arquivo:
        strings = []
        if 'xl/sharedStrings.xml' in arquivo.namelist():
            raiz = ET.fromstring(arquivo.read('xl/sharedStrings.xml'))
            strings = [
                ''.join(t.text or '' for t in item.iter(XML_NS + 't'))
                for item in raiz.findall(XML_NS + 'si')
            ]
        folhas = sorted(
            f for f in arquivo.namelist()
            if re.fullmatch(r'xl/worksheets/sheet\d+\.xml', f)
        )
        if len(folhas) != 1:
            raise ValueError(
                f'Esperava uma unica folha em {caminho.name}; encontrei {len(folhas)}.'
            )
        raiz = ET.fromstring(arquivo.read(folhas[0]))
        linhas = raiz.findall('.//' + XML_NS + 'sheetData/' + XML_NS + 'row')
        if not linhas:
            raise ValueError(f'Excel sem linhas: {caminho}')
        cabecalhos = {}
        for celula in linhas[0].findall(XML_NS + 'c'):
            indice = indice_excel(celula.get('r', ''))
            cabecalhos[indice] = str(valor_celula(celula, strings)).strip()
        for linha in linhas[1:]:
            numero = int(linha.get('r', '0'))
            registo = {}
            for celula in linha.findall(XML_NS + 'c'):
                indice = indice_excel(celula.get('r', ''))
                if indice in cabecalhos and cabecalhos[indice]:
                    registo[cabecalhos[indice]] = valor_celula(celula, strings)
            if registo:
                yield numero, registo


def metadados_linha(linha: dict):
    campos = {}
    medidas = {}
    for coluna, valor in linha.items():
        normalizado = chave_campo(coluna)
        campo = CAMPOS_ESTRUTURAIS.get(normalizado)
        if campo:
            campos[campo] = (str(valor) if valor is not None else '').strip()
        else:
            medidas[coluna] = (str(valor) if valor is not None else '').strip()
    for obrigatorio in ('codigo', 'periodo', 'nome'):
        if obrigatorio not in campos:
            raise ValueError(f'Nao foi encontrada a coluna obrigatoria {obrigatorio}.')
    return campos, medidas


def literal_numero(texto: str, tipo: str, contexto: str):
    if not texto:
        return None
    if texto.strip().casefold() in {'n/a', 'na', 'null', 'none', 'nan', '-', '#n/a'}:
        return None
    # O separador decimal nos ficheiros observados e o ponto. Se existir
    # apenas virgula, tambem aceitamos a grafia decimal portuguesa.
    limpo = texto.strip().replace('\u00a0', '')
    if ',' in limpo and '.' not in limpo:
        limpo = limpo.replace(',', '.')
    try:
        numero = Decimal(limpo)
    except InvalidOperation as exc:
        raise ValueError(f'Valor numerico inesperado ({texto!r}) em {contexto}.') from exc
    if not numero.is_finite():
        raise ValueError(f'Valor nao-finito ({texto!r}) em {contexto}.')
    if tipo == 'inteiro':
        if numero != numero.to_integral_value():
            raise ValueError(f'Esperava contagem inteira, recebi {texto!r} em {contexto}.')
        return Literal(int(numero), datatype=XSD.integer)
    return Literal(str(numero), datatype=XSD.decimal, normalize=False)


def preparar_grafo() -> Graph:
    g = Graph()
    for prefixo, namespace in [
        ('ws', WS), ('dct', DCTERMS), ('rdf', RDF),
        ('rdfs', RDFS), ('xsd', XSD), ('prov', PROV)
    ]:
        g.bind(prefixo, namespace)
    g.add((REGISTO, RDF.type, RDFS.Class))
    g.add((REGISTO, RDFS.label, Literal('Registo municipal', lang='pt')))
    for propriedade, descricao in [
        (MUNICIPIO, 'Município a que o registo diz respeito'),
        (ANO, 'Ano a que o registo diz respeito'),
        (PERIODO, 'Período indicado na fonte (A, T1, T2, T3 ou T4)'),
        (CHAVE_FONTE, 'Identificador ldk existente no ficheiro original'),
    ]:
        g.add((propriedade, RDF.type, RDF.Property))
        g.add((propriedade, RDFS.label, Literal(descricao, lang='pt')))
    return g


def caminho_fonte(pasta: Path, padrao: str) -> Path:
    candidatos = sorted(pasta.glob(padrao))
    if len(candidatos) != 1:
        raise FileNotFoundError(
            f'Era esperado exatamente um ficheiro que corresponda a {padrao!r} '
            f'em {pasta}; foram encontrados {len(candidatos)}: '
            + ', '.join(p.name for p in candidatos)
        )
    return candidatos[0]


def converter_ficheiro(familia: str, ano: int, config: dict,
                       origem: Path, pasta_destino: Path,
                       nomes_por_ine: dict) -> dict:
    g = preparar_grafo()
    dataset = URIRef('https://dados.gov.pt/datasets/' + config['dataset'][ano])
    distribuicao = WS[
        f"distribuicao/dgal-{familia}-{ano}-{config['sufixo_distribuicao']}"
    ]
    leitor = ler_csv(origem) if config['formato'] == 'csv' else ler_xlsx(origem)
    ids_vistos = set()
    municipios_vistos = set()
    indicadores_vistos = set()
    vistos = Counter()

    for n_linha, linha in leitor:
        vistos['linhas'] += 1
        campos, medidas = metadados_linha(linha)
        codigo = campos['codigo'].strip()
        if codigo.isdecimal() and len(codigo) < 4:
            codigo = codigo.zfill(4)  # preserva codigo INE de quatro digitos
        periodo = campos['periodo'].upper().strip()
        nome = nomes_por_ine.get(codigo, campos['nome'].strip())
        if not codigo or not periodo or not nome:
            raise ValueError(
                f'Faltam municipio/periodo/nome em {origem.name}, linha {n_linha}'
            )
        if periodo not in {'A', 'T1', 'T2', 'T3', 'T4'}:
            raise ValueError(
                f'Periodo inesperado {periodo!r} em {origem.name}, linha {n_linha}'
            )
        valores = {}
        for coluna, texto in medidas.items():
            valor = literal_numero(
                texto, config['tipo_valores'],
                f'{origem.name} linha {n_linha}, coluna {coluna}'
            )
            if valor is not None:
                valores[coluna] = valor
        if not valores:
            vistos['linhas_sem_medidas'] += 1
            continue  # nao se inventa observacao quando todos os dados faltam

        identificador = (codigo, periodo)
        if identificador in ids_vistos:
            raise ValueError(
                f'Registo duplicado para municipio {codigo}, periodo {periodo}, '
                f'em {origem.name}, linha {n_linha}'
            )
        ids_vistos.add(identificador)
        uri_registo = WS[
            f'registo/{familia}/{ano}/{quote(periodo)}/{quote(codigo)}'
        ]
        uri_municipio = WS[f'municipio/{quote(codigo)}']
        if uri_municipio not in municipios_vistos:
            municipios_vistos.add(uri_municipio)
            g.add((uri_municipio, RDF.type, DCTERMS.Location))
            g.add((uri_municipio, DCTERMS.identifier, Literal(codigo)))
        g.add((uri_municipio, RDFS.label, Literal(nome, lang='pt')))
        g.add((uri_registo, RDF.type, REGISTO))
        g.add((uri_registo, MUNICIPIO, uri_municipio))
        g.add((uri_registo, ANO, Literal(str(ano), datatype=XSD.gYear)))
        g.add((uri_registo, PERIODO, Literal(periodo)))
        g.add((uri_registo, DCTERMS.isPartOf, dataset))
        g.add((uri_registo, PROV.wasDerivedFrom, distribuicao))
        if campos.get('chave'):
            g.add((uri_registo, CHAVE_FONTE, Literal(campos['chave'])))

        for coluna, valor in valores.items():
            uri_indicador = WS[
                f'indicador/{familia}/{identificador_campo(coluna)}'
            ]
            g.add((uri_registo, uri_indicador, valor))
            if uri_indicador not in indicadores_vistos:
                indicadores_vistos.add(uri_indicador)
                g.add((uri_indicador, RDF.type, RDF.Property))
                g.add((uri_indicador, RDFS.label, Literal(coluna, lang='pt')))
                g.add((uri_indicador, DCTERMS.identifier, Literal(coluna)))
                g.add((uri_indicador, RDFS.range,
                       XSD.integer if config['tipo_valores'] == 'inteiro'
                       else XSD.decimal))
        vistos['registos_com_medidas'] += 1
        vistos['medidas'] += len(valores)

    destino = pasta_destino / f'{familia}-{ano}.ttl'
    g.serialize(destination=str(destino), format='turtle', encoding='utf-8')
    return {
        'ficheiro': destino.name,
        'linhas': vistos['linhas'],
        'registos': vistos['registos_com_medidas'],
        'sem_medidas': vistos['linhas_sem_medidas'],
        'municipios': len(municipios_vistos),
        'indicadores': len(indicadores_vistos),
        'medidas': vistos['medidas'],
        'triplos': len(g),
    }


def carregar_nomes_municipios(pasta_dados: Path) -> dict:
    # O XLSX de Qualidade 2017 contem os nomes corretamente acentuados;
    # usa-se o codigo INE para corrigir o ruido de encoding dos CSV.
    fonte = caminho_fonte(pasta_dados, 'QualidadeGestaoPublica-2017*.xlsx')
    nomes = {}
    for _, linha in ler_xlsx(fonte):
        campos, _ = metadados_linha(linha)
        codigo = campos['codigo'].zfill(4)
        if codigo and campos['nome']:
            nomes.setdefault(codigo, campos['nome'])
    if len(nomes) != 308:
        raise ValueError(f'Esperavam-se 308 codigos de municipios, existem {len(nomes)} no XLSX de referencia.')
    return nomes


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    pasta_script = Path(__file__).resolve().parent
    parser.add_argument('--dados', type=Path, default=pasta_script / 'dados',
                        help='Pasta com os 12 ficheiros originais')
    parser.add_argument('--saida', type=Path, default=pasta_script / 'convertidos',
                        help='Pasta de destino dos ficheiros Turtle')
    args = parser.parse_args(argv)
    if not args.dados.is_dir():
        parser.error(f'Pasta de dados inexistente: {args.dados}')
    args.saida.mkdir(parents=True, exist_ok=True)
    nomes_por_ine = carregar_nomes_municipios(args.dados)
    resumo = []
    for familia, config in FONTES.items():
        for ano in (2017, 2018, 2019):
            origem = caminho_fonte(args.dados, config['padrao'].format(ano=ano))
            resultado = converter_ficheiro(familia, ano, config, origem, args.saida, nomes_por_ine)
            resumo.append(resultado)
            print(
                f"OK  {resultado['ficheiro']:<43} "
                f"{resultado['registos']:>5} registos | "
                f"{resultado['triplos']:>7} triplos | "
                f"{resultado['sem_medidas']:>3} linhas sem medidas"
            )
    print(
        f'\nConcluido: {len(resumo)} ficheiros TTL, '
        f"{sum(r['registos'] for r in resumo):,} registos, "
        f"{sum(r['triplos'] for r in resumo):,} triplos (soma por ficheiro)."
    )
    print('O catalogo DCAT-AP nao foi modificado.')


if __name__ == '__main__':
    try:
        main()
    except (ValueError, FileNotFoundError, zipfile.BadZipFile) as exc:
        print(f'ERRO: {exc}', file=sys.stderr)
        sys.exit(1)
