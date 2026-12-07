#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Gerar, de forma reprodutível, o catálogo DCAT-AP do Grupo 7.

Entrada:  metadados dos 12 datasets integrados no próprio script (sem CSV externo).
Saída:   catalogo_dgal.ttl (na mesma pasta do script)


Os URIs criados pelo Grupo 7 usam a base PROPOSTA no relatório; é necessário
registar/configurar https://w3id.org/ws-megsi-g7/ antes de a anunciar como resolúvel.
"""

import argparse
import csv
import io
from pathlib import Path
from urllib.parse import urlparse
from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.namespace import DCTERMS as DCT, FOAF, RDF, SKOS, XSD

# Inventário interno de metadados: não é necessário adicionar um CSV ao Git.
INVENTORY_CSV = """serie,ano,dataset_portal_id,dataset_titulo_normalizado,dataset_descricao_portal,dataset_descricao_normalizada,dataset_criacao,dataset_atualizacao,dataset_landing_page,palavras_chave_portal,palavras_chave_normalizadas,temas_ue,fonte_temas,distribuicao_titulo_portal,ficheiro_nome,ficheiro_local_referencia,formato,distribuicao_criacao,distribuicao_atualizacao,distribuicao_url_original,distribuicao_url_estavel,tamanho_bytes_verificado,sha1_portal,sha256_local_verificado,licenca_uri,nota_mime
receitas,2017,5aec2cbcc8d8c9402d2ea187,Receitas Municipais 2017,Receitas municipais do ano de 2017 com trimestres e anual,Receitas municipais de 2017 com informação trimestral; o ficheiro original não fornece valores nas linhas anuais.,2018-05-04,2018-05-14,https://dados.gov.pt/datasets/receitas-municipais-2017,derrama|financiamento|imi|imt|irc|iuc|receita|transferencias,derrama|financiamento|IMI|IMT|IRC|IUC|receitas|transferências,ECON,"Classificação interpretativa do Grupo 7, não proveniente da DGAL",AIIRM2017.csv,AIIRM2017.csv,ReceitasMunicipais-2017.csv,CSV,2018-05-10,2018-05-10,https://dados.gov.pt/s/resources/receitas-municipais-2017/20180510-170830/AIIRM2017.csv,https://dados.gov.pt/api/1/datasets/r/c86a8476-5b0f-4cfd-84f0-70746d56b982,174991,66897eb2f2ea54f3175e7a84bc7fccf632d6f1ef,e4df171d261499f425b0da564e25cd601df17a4be221fb5aa9b2d814c24a6ce8,http://publications.europa.eu/resource/authority/licence/CC_BY_4_0,Normalizado por formato para text/csv; análise automática do portal indicava text/plain
receitas,2018,5fe9e3c5454ae31c789fcdaa,Receitas Municipais 2018,Receitas municipais do ano de 2018 com trimestres e anual,Receitas municipais do ano de 2018 com trimestres e anual,2020-12-28,2020-12-28,https://dados.gov.pt/datasets/receitas-municipais-2018-1,derrama|financiamento|imi|imt|irc|iuc|receita|tranferencias,derrama|financiamento|IMI|IMT|IRC|IUC|receitas|transferências,ECON,"Classificação interpretativa do Grupo 7, não proveniente da DGAL",aiirmano-anual-2018.csv,aiirmano-anual-2018.csv,ReceitasMunicipais-2018.csv,CSV,2020-12-28,2020-12-28,https://dados.gov.pt/s/resources/receitas-municipais-2018-1/20201228-140519/aiirmano-anual-2018.csv,https://dados.gov.pt/api/1/datasets/r/0a08e931-f7d1-4923-b115-0c741b4078bd,215989,b6936c1cec35adc30e3cdc40389ae3f9a0640957,5a8f48e823d5d9abdc71afbb812dcfc5a1cbbdbaa4bbba691898fd0a16d30f90,http://publications.europa.eu/resource/authority/licence/CC_BY_4_0,Normalizado por formato para text/csv; análise automática do portal indicava text/plain
receitas,2019,5fe9ef45454ae348df31c464,Receitas Municipais 2019,Receitas municipais do ano de 2019 com trimestres e anual,Receitas municipais do ano de 2019 com trimestres e anual,2020-12-28,2020-12-28,https://dados.gov.pt/datasets/receitas-municipais-2019,derrama|financiamento|imi|imt|irc|iuc|receita|transferencias,derrama|financiamento|IMI|IMT|IRC|IUC|receitas|transferências,ECON,"Classificação interpretativa do Grupo 7, não proveniente da DGAL",aiirmano-anual-2019.csv,aiirmano-anual-2019.csv,ReceitasMunicipais-2019.csv,CSV,2020-12-28,2020-12-28,https://dados.gov.pt/s/resources/receitas-municipais-2019/20201228-144444/aiirmano-anual-2019.csv,https://dados.gov.pt/api/1/datasets/r/13a1d379-448d-46cd-980f-5230ad78cf82,216821,fcfc35aecbcf209c7841c80dc1a6d55a8b469875,db08cf8e0ab12201a37e625dda9478c8520a7185c323690bff50cd78bf139ceb,http://publications.europa.eu/resource/authority/licence/CC_BY_4_0,Normalizado por formato para text/csv; análise automática do portal indicava text/plain
despesas,2017,5aec25a9c8d8c9292ff09779,Despesas Municipais 2017,Despesas municipais do ano de 2017 com trimestres e anual,Despesas municipais de 2017 com informação trimestral; o ficheiro original não apresenta linhas anuais.,2018-05-04,2018-05-14,https://dados.gov.pt/datasets/despesas-municipais-2017,despesa|encargos|investimentos|juros|migrado,despesas|encargos|investimentos|juros,ECON,"Classificação interpretativa do Grupo 7, não proveniente da DGAL",AIIIDM2017.csv,AIIIDM2017.csv,DespesasMunicipais-2017.csv,CSV,2018-05-10,2018-05-10,https://dados.gov.pt/s/resources/despesas-municipais-2017/20180510-165815/AIIIDM2017.csv,https://dados.gov.pt/api/1/datasets/r/e0d4ca61-f71a-4e17-a880-2a9476dd3a00,192022,32b824ea668ba2f692db17e7f4c05fb65a7339fd,1efdc5b45f0f720422d53066bf0271682af4012d1aea470d99b185b0e2f20e35,http://publications.europa.eu/resource/authority/licence/CC_BY_4_0,Normalizado por formato para text/csv; análise automática do portal indicava text/plain
despesas,2018,5fe9ea0a454ae335feb99666,Despesas Municipais 2018,Despesas municipais do ano de 2018 com trimestres e anual,Despesas municipais do ano de 2018 com trimestres e anual,2020-12-28,2020-12-28,https://dados.gov.pt/datasets/despesas-municipais-2018-1,despesa|encargos|investimentos|juros|migrado,despesas|encargos|investimentos|juros,ECON,"Classificação interpretativa do Grupo 7, não proveniente da DGAL",despesasmunicipais-2018.csv,despesasmunicipais-2018.csv,DespesasMunicipais-2018(1).csv,CSV,2020-12-28,2020-12-28,https://dados.gov.pt/s/resources/despesas-municipais-2018-1/20201228-142558/despesasmunicipais-2018.csv,https://dados.gov.pt/api/1/datasets/r/5a8f604d-d9b5-4628-a4b3-016b4a8ae095,246534,3824f9dceeae935548f91a5920e18d239ef5c6af,fe0f411ec6f5f2d004e5076b41d66e3ea6c570d76702f1e79a7e17fdfdffad07,http://publications.europa.eu/resource/authority/licence/CC_BY_4_0,Normalizado por formato para text/csv; análise automática do portal indicava text/plain
despesas,2019,5fe9ee8f454ae3460ab772cb,Despesas Municipais 2019,Despesas municipais do ano de 2019 com trimestres e anual,Despesas municipais do ano de 2019 com trimestres e anual,2020-12-28,2020-12-28,https://dados.gov.pt/datasets/despesas-municipais-2019,despesas|encargos|investimentos|juros|migrado,despesas|encargos|investimentos|juros,ECON,"Classificação interpretativa do Grupo 7, não proveniente da DGAL",despesasmunicipais-2019.csv,despesasmunicipais-2019.csv,DespesasMunicipais-2019(1).csv,CSV,2020-12-28,2020-12-28,https://dados.gov.pt/s/resources/despesas-municipais-2019/20201228-144209/despesasmunicipais-2019.csv,https://dados.gov.pt/api/1/datasets/r/c8381a50-808f-495f-af3c-932a37d60c52,247353,1cfd39a2b3892aacfd2026d1fc7f1ccec2e5ac79,603ae57585d2f6c570499ffb682460efb968fca48f04d1ef224e9dea01378657,http://publications.europa.eu/resource/authority/licence/CC_BY_4_0,Normalizado por formato para text/csv; análise automática do portal indicava text/plain
qualidade,2017,617c04a5078190e07b27b0ac,Qualidade da Gestão Pública e Sustentabilidade Financeira 2017,Qualidade da gestão pública e sustentabilidade financeira 2017 com trimestres e anual,Qualidade da gestão pública e sustentabilidade financeira 2017 com trimestres e anual,2021-10-29,2021-10-29,https://dados.gov.pt/datasets/qualidade-gestao-publica-2017-1,assistencia|divida|endividamento|execucao|independencia-financeira|pagamentos-em-atraso,assistência|dívida|endividamento|execução|independência financeira|pagamentos em atraso,ECON|GOVE,"Classificação interpretativa do Grupo 7, não proveniente da DGAL",aiqgp2017.xlsx,aiqgp2017.xlsx,QualidadeGestaoPublica-2017.xlsx,XLSX,2021-10-29,2021-10-29,https://dados.gov.pt/s/resources/qualidade-gestao-publica-2017-1/20211029-152650/aiqgp2017.xlsx,https://dados.gov.pt/api/1/datasets/r/b7fcb49a-1fcd-45a0-a35b-6e85d241062a,202488,9de952e982ec11f43ff673d92ea2da287568b7ac,e554ab492f9751f157e8b12c4cf2f0e5c1dcac18f6f7237b0426d2cb244d0d63,http://publications.europa.eu/resource/authority/licence/CC_BY_4_0,Normalizado para MIME oficial XLSX; ficha da distribuição indicava application/octet-stream
qualidade,2018,617c0529078190e2f46d892b,Qualidade da Gestão Pública e Sustentabilidade Financeira 2018,Qualidade da gestão pública e sustentabilidade financeira 2018 com trimestres e anual,Qualidade da gestão pública e sustentabilidade financeira 2018 com trimestres e anual,2021-10-29,2021-10-29,https://dados.gov.pt/datasets/qualidade-gestao-publica-2018-1,assistencia|divida|endividamento|execucao|independencia-financeira|pagamentos-em-atraso,assistência|dívida|endividamento|execução|independência financeira|pagamentos em atraso,ECON|GOVE,"Classificação interpretativa do Grupo 7, não proveniente da DGAL",aiqgp2018.xlsx,aiqgp2018.xlsx,QualidadeGestaoPublica-2018.xlsx,XLSX,2021-10-29,2021-10-29,https://dados.gov.pt/s/resources/qualidade-gestao-publica-2018-1/20211029-152902/aiqgp2018.xlsx,https://dados.gov.pt/api/1/datasets/r/5b70a071-d088-4908-9990-a3f4495176e7,200764,21ddd2b01b1fcd046044d316806420bcfe85703f,681d5145f7d309d0949de3f25b68d016ec1a7eb614b269f0e4879ac50526dec3,http://publications.europa.eu/resource/authority/licence/CC_BY_4_0,Normalizado para MIME oficial XLSX; ficha da distribuição indicava application/octet-stream
qualidade,2019,617c057e078190e466b678bd,Qualidade da Gestão Pública e Sustentabilidade Financeira 2019,Qualidade da gestão pública e sustentabilidade financeira 2019 com trimestres e anual,Qualidade da gestão pública e sustentabilidade financeira 2019 com trimestres e anual,2021-10-29,2021-10-29,https://dados.gov.pt/datasets/qualidade-gestao-publica-2019,assistencia|divida|endividamento|execucao|independencia-financeira|pagamentos-em-atraso,assistência|dívida|endividamento|execução|independência financeira|pagamentos em atraso,ECON|GOVE,"Classificação interpretativa do Grupo 7, não proveniente da DGAL",aiqgp2019.xlsx,aiqgp2019.xlsx,QualidadeGestaoPublica-2019.xlsx,XLSX,2021-10-29,2021-10-29,https://dados.gov.pt/s/resources/qualidade-gestao-publica-2019/20211029-153025/aiqgp2019.xlsx,https://dados.gov.pt/api/1/datasets/r/41f1f224-4372-4a55-bf94-5a47435d8d0f,201782,c4065ce1704296ea5ae389cc16b20dd3ef97270d,9ceb45965d7473e9541953f95289af85a709603a6468287ef8fe139604bc4cde,http://publications.europa.eu/resource/authority/licence/CC_BY_4_0,Normalizado para MIME oficial XLSX; ficha da distribuição indicava application/octet-stream
rh,2017,5aec2c20c8d8c93e678127b3,Recursos Humanos dos Municípios 2017,Recursos Humanos de 2017 com trimestres e anual,"Recursos humanos municipais em 2017, com informação anual.",2018-05-04,2018-05-14,https://dados.gov.pt/datasets/recursos-humanos-2017,cargos|comissao-servico|dirigentes|eleitos|funcionarios|migrado|tecnicos|vinculo,cargos|comissão de serviço|dirigentes|eleitos|funcionários|técnicos|vínculo,GOVE,"Classificação interpretativa do Grupo 7, não proveniente da DGAL",AIVRH2017.xlsx,AIVRH2017.xlsx,RecursosHumanos-2017.xlsx,XLSX,2018-05-10,2018-05-10,https://dados.gov.pt/s/resources/recursos-humanos-2017/20180510-170333/AIVRH2017.xlsx,https://dados.gov.pt/api/1/datasets/r/43e9f0c8-c00a-4708-afdc-fbc094e45c28,27130,e9749fcb083d15f1915e1504568cc2e4f941f2b3,7e3bca2ae3d6b943674900a6454e29d8e08bb09699e70d5d6f75f7a7c71b2467,http://publications.europa.eu/resource/authority/licence/CC_BY_4_0,Normalizado para MIME oficial XLSX; ficha da distribuição indicava application/octet-stream
rh,2018,617c129b0781901f38f5f8f9,Recursos Humanos dos Municípios 2018,Recursos Humanos de 2018 com trimestres e anual,Recursos Humanos de 2018 com trimestres e anual,2021-10-29,2021-12-13,https://dados.gov.pt/datasets/recursos-humanos-2018-1,cargos|comissao-servico|dirigentes|eleitos|funcionarios|migrado|tecnicos|vinculo,cargos|comissão de serviço|dirigentes|eleitos|funcionários|técnicos|vínculo,GOVE,"Classificação interpretativa do Grupo 7, não proveniente da DGAL",Recursos Humanos,aivrh2018v2.xlsx,RecursosHumanos-2018.xlsx,XLSX,2021-10-29,2021-12-13,https://dados.gov.pt/s/resources/recursos-humanos-2018-1/20211213-113310/aivrh2018v2.xlsx,https://dados.gov.pt/api/1/datasets/r/6097cef5-ad43-41e2-9c46-3e54165dc0ff,122249,cba56c6086081238c00d40a13098884787650c76,18e3e01036e25ff31688867e10eaa3f653aea027f7b83ccf723b307c7359a2b1,http://publications.europa.eu/resource/authority/licence/CC_BY_4_0,Normalizado para MIME oficial XLSX; ficha da distribuição indicava application/octet-stream
rh,2019,617c134e078190226b638f7d,Recursos Humanos dos Municípios 2019,Recursos Humanos de 2019 com trimestres e anual,Recursos Humanos de 2019 com trimestres e anual,2021-10-29,2021-12-13,https://dados.gov.pt/datasets/recursos-humanos-2019,cargos|comissao-servico|dirigentes|eleitos|funcionarios|migrado|tecnicos|vinculo,cargos|comissão de serviço|dirigentes|eleitos|funcionários|técnicos|vínculo,GOVE,"Classificação interpretativa do Grupo 7, não proveniente da DGAL",Recursos Humanos 2019,aivrh2019v2.xlsx,RecursosHumanos-2019.xlsx,XLSX,2021-10-29,2021-12-13,https://dados.gov.pt/s/resources/recursos-humanos-2019/20211213-113521/aivrh2019v2.xlsx,https://dados.gov.pt/api/1/datasets/r/c7b98edd-21fd-4218-87da-ec195674d2f2,122187,a89fa42820005d4ed6f4ae2fe4e543cce2830ce5,c854d0ae01840a8a33c04d2364ff346abfab78103a3aa337e416c300ab4ecdfc,http://publications.europa.eu/resource/authority/licence/CC_BY_4_0,Normalizado para MIME oficial XLSX; ficha da distribuição indicava application/octet-stream
"""

HERE = Path(__file__).resolve().parent
OUTPUT = HERE / 'catalogo_dgal.ttl'

# Mesmo namespace proposto na secção 6.1 do relatório. Endereço ainda não registado.
BASE = Namespace('https://w3id.org/ws-megsi-g7/')
DCAT = Namespace('http://www.w3.org/ns/dcat#')
SPDX = Namespace('http://spdx.org/rdf/terms#')
EU_THEME = Namespace('http://publications.europa.eu/resource/authority/data-theme/')
EU_FORMAT = Namespace('http://publications.europa.eu/resource/authority/file-type/')
EU_COUNTRY = Namespace('http://publications.europa.eu/resource/authority/country/')
EU_LANG = Namespace('http://publications.europa.eu/resource/authority/language/')
EU_ACCESS = Namespace('http://publications.europa.eu/resource/authority/access-right/')
IANA_MEDIA = Namespace('http://www.iana.org/assignments/media-types/')
VCARD = Namespace('http://www.w3.org/2006/vcard/ns#')
ADMS_PUBLISHER_TYPE = Namespace('http://purl.org/adms/publishertype/')

# Ponto de contacto INSTITUCIONAL da DGAL (não é um responsável técnico do dataset).
# Fonte oficial: https://portalautarquico.dgal.gov.pt/pt-PT/alertas/estabelecimento-de-comunicacoes-com-a-dgal/
DGAL_CONTACT_EMAIL = URIRef('mailto:comunicacoes@dgal.gov.pt')
DGAL_CONTACT_PAGE = URIRef('https://portalautarquico.dgal.gov.pt/pt-PT/contactos/')
DGAL_HOMEPAGE = URIRef('https://portalautarquico.dgal.gov.pt/pt-PT/')
EU_THEME_SCHEME = URIRef('http://publications.europa.eu/resource/authority/data-theme')
EU_THEME_LABELS = {
    'ECON': 'Economia e Finanças',
    'GOVE': 'Governo e Setor Público',
}


SERIES = {
    'receitas': ('receitas-municipais','Receitas Municipais','Dados de receitas municipais entre 2017 e 2019.'),
    'despesas': ('despesas-municipais','Despesas Municipais','Dados de despesas municipais entre 2017 e 2019.'),
    'qualidade': ('qualidade-gestao-publica','Qualidade da Gestão Pública e Sustentabilidade Financeira','Dados de qualidade da gestão pública e sustentabilidade financeira entre 2017 e 2019.'),
    'rh': ('recursos-humanos','Recursos Humanos dos Municípios','Dados de recursos humanos dos municípios entre 2017 e 2019.'),
}


def load_inventory():
    data=list(csv.DictReader(io.StringIO(INVENTORY_CSV)))
    if len(data)!=12: raise ValueError(f'Esperados 12 datasets: encontrados {len(data)}')
    ids=set(); uris=set(); resources=set()
    for r in data:
        key=(r['serie'],int(r['ano']))
        if r['serie'] not in SERIES or r['ano'] not in ('2017','2018','2019') or key in ids:
            raise ValueError(f'Chave de série/ano inválida ou repetida: {key}')
        ids.add(key)
        uri=r['dataset_landing_page']
        if uri in uris or r['distribuicao_url_estavel'] in resources: raise ValueError(f'URI duplicado: {key}')
        uris.add(uri); resources.add(r['distribuicao_url_estavel'])
        if len(r['sha256_local_verificado']) != 64: raise ValueError(f'SHA-256 inválido: {key}')
        if not (len(r['dataset_portal_id'])==24 and all(c in '0123456789abcdef' for c in r['dataset_portal_id'])): raise ValueError(f'ID do portal inválido: {key}')
        if int(r['tamanho_bytes_verificado'])<=0: raise ValueError(f'Tamanho inválido: {key}')
        if r['formato'] not in ('CSV','XLSX'):raise ValueError(f'Formato inválido: {key}')
        if not r['licenca_uri']:raise ValueError(f'Licença em falta: {key}')
        for field in ('dataset_landing_page','distribuicao_url_estavel','distribuicao_url_original','licenca_uri'):
            p=urlparse(r[field]);
            if p.scheme not in ('http','https') or not p.netloc:raise ValueError(f'URL inválido: {field} de {key}')
    return sorted(data,key=lambda x:(x['serie'],int(x['ano'])))


def text(g, s, p, value, lang='pt'):
    if value: g.add((s,p,Literal(value,lang=lang)))


def period(g, uri, initial, final):
    g.add((uri, RDF.type, DCT.PeriodOfTime))
    g.add((uri, DCAT.startDate, Literal(initial,datatype=XSD.date)))
    g.add((uri, DCAT.endDate, Literal(final,datatype=XSD.date)))


def make_graph(rows):
    g=Graph()
    for prefix,uri in [('ws',BASE),('dcat',DCAT),('dct',DCT),('foaf',FOAF),('skos',SKOS),('spdx',SPDX),('vcard',VCARD),('rdf',RDF),('xsd',XSD)]:
        g.bind(prefix,uri)
    catalog=BASE['catalogo']; group=BASE['agente/grupo-7']; dgal=URIRef('https://dados.gov.pt/organizations/direccao-geral-das-autarquias-locais')
    contato_dgal = BASE['contacto/dgal']


    g.add((group,RDF.type,FOAF.Agent));text(g,group,FOAF.name,'Grupo 7')
    g.add((group,DCT.type,ADMS_PUBLISHER_TYPE['Academia-ScientificOrganisation']))
    g.add((dgal,RDF.type,FOAF.Agent));text(g,dgal,FOAF.name,'Direção-Geral das Autarquias Locais')
    g.add((dgal,DCT.type,ADMS_PUBLISHER_TYPE.NationalAuthority))
    g.add((dgal,FOAF.homepage,DGAL_HOMEPAGE))

    # Um único contacto institucional reutilizado pelos 12 datasets originais.
    # O portal não identifica um contacto específico para cada dataset.
    g.add((contato_dgal,RDF.type,VCARD.Kind))
    text(g,contato_dgal,VCARD.fn,'Contacto institucional geral da DGAL')
    g.add((contato_dgal,VCARD.hasEmail,DGAL_CONTACT_EMAIL))
    g.add((contato_dgal,VCARD.hasURL,DGAL_CONTACT_PAGE))

    # Reutilização do vocabulário de temas da União Europeia (não se criam novos conceitos).
    # Estas declarações mínimas ajudam a validar o grafo local sem importar toda a taxonomia.
    g.add((EU_THEME_SCHEME,RDF.type,SKOS.ConceptScheme))
    text(g,EU_THEME_SCHEME,DCT.title,'Temas de dados da UE')
    for code,label in EU_THEME_LABELS.items():
        concept=EU_THEME[code]
        g.add((concept,RDF.type,SKOS.Concept))
        g.add((concept,SKOS.inScheme,EU_THEME_SCHEME))
        g.add((concept,SKOS.prefLabel,Literal(label,lang='pt')))
        g.add((concept,SKOS.notation,Literal(code)))

    # Uma distribuição utiliza um IRI oficial da licença CC BY 4.0.
    # Declaração mínima do tipo para validação local de dct:license.
    g.add((URIRef('http://publications.europa.eu/resource/authority/licence/CC_BY_4_0'),
           RDF.type,DCT.LicenseDocument))

    g.add((catalog,RDF.type,DCAT.Catalog))
    text(g,catalog,DCT.title,'Catálogo DGAL — seleção Grupo 7 (2017–2019)')
    text(g,catalog,DCT.description,'Catálogo académico de 12 conjuntos de dados originais da DGAL, organizados pelo Grupo 7 em quatro séries temáticas de 2017 a 2019.')
    g.add((catalog,DCT.publisher,group))
    g.add((catalog,DCAT.themeTaxonomy,EU_THEME_SCHEME))
    g.add((catalog,DCT.language,EU_LANG.POR))

    for key,(slug,label,desc) in SERIES.items():
        series=BASE[f'dataset/serie-{slug}']; t=BASE['intervalo/2017-2019']
        g.add((series,RDF.type,DCAT.DatasetSeries))
        text(g,series,DCT.title,label);text(g,series,DCT.description,desc)
        g.add((series,DCT.publisher,group))  # Série construída pelo Grupo 7, não publicada pela DGAL
        g.add((series,DCT.spatial,EU_COUNTRY.PRT))
        g.add((series,DCT.temporal,t))
        g.add((series,DCT.accrualPeriodicity,URIRef('http://publications.europa.eu/resource/authority/frequency/ANNUAL')))
        for concept in sorted({c for r in rows if r['serie']==key for c in r['temas_ue'].split('|')}):
            g.add((series,DCAT.theme,EU_THEME[concept]))
    period(g, BASE['intervalo/2017-2019'], '2017-01-01','2019-12-31')
    for year in (2017,2018,2019):
        period(g,BASE[f'intervalo/{year}'],f'{year}-01-01',f'{year}-12-31')

    for r in rows:
        key=r['serie']; year=int(r['ano']); slug=SERIES[key][0]
        # URI oficial do recurso da DGAL. Não criar um segundo dataset por converter o formato.
        dataset=URIRef(r['dataset_landing_page'])
        distrib=BASE[f'distribuicao/dgal-{slug}-{year}-{r["formato"].lower()}']
        checksum=BASE[f'checksum/dgal-{slug}-{year}-sha256']
        g.add((catalog,DCAT.dataset,dataset))
        g.add((dataset,RDF.type,DCAT.Dataset))
        text(g,dataset,DCT.title,r['dataset_titulo_normalizado'])
        text(g,dataset,DCT.description,r['dataset_descricao_normalizada'])
        g.add((dataset,DCT.publisher,dgal))
        # Enriquecimento dos metadados: contacto geral da instituição, não da equipa técnica.
        g.add((dataset,DCAT.contactPoint,contato_dgal))
        g.add((dataset,DCT.identifier,Literal(r['dataset_portal_id'],datatype=XSD.string)))
        g.add((dataset,DCT.issued,Literal(r['dataset_criacao'],datatype=XSD.date)))
        g.add((dataset,DCT.modified,Literal(r['dataset_atualizacao'],datatype=XSD.date)))
        g.add((dataset,DCT.temporal,BASE[f'intervalo/{year}']))
        g.add((dataset,DCT.spatial,EU_COUNTRY.PRT))
        g.add((dataset,DCAT.inSeries,BASE[f'dataset/serie-{slug}']))
        g.add((dataset,DCAT.distribution,distrib))
        g.add((dataset,DCAT.landingPage,URIRef(r['dataset_landing_page'])))
        g.add((dataset,DCT.accessRights,EU_ACCESS.PUBLIC))
        g.add((dataset,DCT.accrualPeriodicity,URIRef('http://publications.europa.eu/resource/authority/frequency/NEVER')))
        for concept in r['temas_ue'].split('|'):
            g.add((dataset,DCAT.theme,EU_THEME[concept]))
        for kw in r['palavras_chave_normalizadas'].split('|'):
            text(g,dataset,DCAT.keyword,kw)
        # accrualPeriodicity = NEVER segue o relatório (portal: Desconhecida). Não preencher creator ou relation sem fonte.

        g.add((distrib,RDF.type,DCAT.Distribution))
        text(g,distrib,DCT.title,r['distribuicao_titulo_portal'])
        text(g,distrib,DCT.description,f'Ficheiro original {r["formato"]} de {r["dataset_titulo_normalizado"]}, disponibilizado pela DGAL.')
        g.add((distrib,DCAT.accessURL,URIRef(r['distribuicao_url_estavel'])))
        g.add((distrib,DCAT.downloadURL,URIRef(r['distribuicao_url_estavel'])))
        g.add((distrib,DCT.format,EU_FORMAT[r['formato']]))
        media = 'text/csv' if r['formato']=='CSV' else 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        g.add((distrib,DCAT.mediaType,IANA_MEDIA[media]))
        g.add((distrib,DCT.license,URIRef(r['licenca_uri'])))
        g.add((distrib,URIRef('http://www.w3.org/ns/adms#status'),URIRef('http://publications.europa.eu/resource/authority/distribution-status/COMPLETED')))
        g.add((distrib,DCAT.byteSize,Literal(int(r['tamanho_bytes_verificado']),datatype=XSD.nonNegativeInteger)))
        g.add((distrib,DCT.issued,Literal(r['distribuicao_criacao'],datatype=XSD.date)))
        g.add((distrib,SPDX.checksum,checksum))

        g.add((checksum,RDF.type,SPDX.Checksum))
        g.add((checksum,SPDX.algorithm,SPDX.checksumAlgorithm_sha256))
        g.add((checksum,SPDX.checksumValue,Literal(r['sha256_local_verificado'].lower(),datatype=XSD.hexBinary)))
    return g


def verificar_regras_essenciais(g):
    """Conferência local básica; NÃO substitui a validação SHACL."""
    def exigir(s,p,minimo=1,maximo=None):
        n=sum(1 for _ in g.objects(s,p))
        if n<minimo or (maximo is not None and n>maximo):
            raise ValueError(f'Cardinalidade violada: {s} / {p} : {n} valores')
    catalogos=set(g.subjects(RDF.type,DCAT.Catalog))
    datasets=set(g.subjects(RDF.type,DCAT.Dataset))
    series=set(g.subjects(RDF.type,DCAT.DatasetSeries))
    distribs=set(g.subjects(RDF.type,DCAT.Distribution))
    contactos=set(g.subjects(RDF.type,VCARD.Kind))
    checksums=set(g.subjects(RDF.type,SPDX.Checksum))
    if tuple(map(len,(catalogos,datasets,series,distribs,contactos,checksums))) != (1,12,4,12,1,12):
        raise ValueError('Contagens inesperadas de recursos do perfil.')
    for c in catalogos:
        for p in (DCT.title,DCT.description,DCT.publisher): exigir(c,p,1,1)
        exigir(c,DCAT.dataset,12,12)
    for d in datasets:
        for p in (DCT.title,DCT.description,DCT.publisher,DCT.temporal,DCAT.inSeries): exigir(d,p,1,1)
        exigir(d,DCAT.distribution,1)
        exigir(d,DCAT.contactPoint,1,1)
        if (next(g.objects(d,DCAT.contactPoint)),RDF.type,VCARD.Kind) not in g:
            raise ValueError(f'Contacto não é vcard:Kind: {d}')
    for s in series:
        for p in (DCT.title,DCT.description,DCT.temporal): exigir(s,p,1,1)
        # Não exigir dcat:distribution nem dcat:inSeries às séries.
    for d in distribs:
        exigir(d,DCAT.accessURL,1)
        exigir(d,DCT.license,1,1)  # Restrição deliberada do Grupo 7.
        exigir(d,SPDX.checksum,1,1)
    for checksum in checksums:
        exigir(checksum,SPDX.algorithm,1,1)
        exigir(checksum,SPDX.checksumValue,1,1)
    for p in g.subjects(RDF.type,DCT.PeriodOfTime):
        exigir(p,DCAT.startDate,1,1); exigir(p,DCAT.endDate,1,1)
    for agent in g.subjects(RDF.type,FOAF.Agent): exigir(agent,FOAF.name,1)
    for contact in contactos:
        exigir(contact,VCARD.fn,1,1)
        exigir(contact,VCARD.hasEmail,1)
        exigir(contact,VCARD.hasURL,1)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--saida',type=Path,default=OUTPUT)
    args=ap.parse_args()
    rows=load_inventory()
    g=make_graph(rows)
    verificar_regras_essenciais(g)
    args.saida.parent.mkdir(parents=True,exist_ok=True)
    g.serialize(destination=str(args.saida),format='turtle',encoding='utf-8')
    print(f'Gerado: {args.saida} | triplos: {len(g)} | datasets: {sum(1 for _ in g.subjects(RDF.type,DCAT.Dataset))} | séries: {sum(1 for _ in g.subjects(RDF.type,DCAT.DatasetSeries))}')

if __name__=='__main__': main()