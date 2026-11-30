"""Adaptadores por formato. Falha explícita se uma listagem não renderizar."""
import hashlib
import re
from urllib.parse import urlsplit
from scrapers import ufc
from scrapers.common import item, link, texto, conteudo
from services.classifier import normalizar
from services.deadline import data_publicacao, hoje

NOMES = {'ufc':'UFC - Portal de Editais','prex':'UFC - PREX','prograd':'UFC - PROGRAD','prppg':'UFC - PRPPG','prae':'UFC - PRAE','ccv':'UFC - CCV','cnpq':'CNPq - Chamadas Públicas','funcap':'FUNCAP - Editais e Chamadas'}
EXTRAS = {'prex':['extensao'],'prppg':['pesquisa'],'prae':['assistencia-estudantil'],'ccv':['concurso-publico'],'cnpq':['pesquisa','chamada-publica'],'funcap':['pesquisa']}


def raiz(soup): return soup.select_one("#content-core, main, #conteudo, #content") or soup


def wordpress(soup,base):
    for a in raiz(soup).select('h2 a[href], h3 a[href], .entry-title a[href]'):
        titulo, url = texto(a), link(base,a.get('href'))
        if not titulo or not url or urlsplit(url).netloc != urlsplit(base).netloc: continue
        if not re.search(r'edita[li]|chamada|sele[cç][aã]o|bolsa|monitoria|aux[ií]lio|resultado|aditivo|processo seletivo',titulo,re.I): continue
        yield item(titulo,url)


def prex(soup,base):
    for a in raiz(soup).select('a[href]'):
        if not re.match(r'\s*edital\s*n',normalizar(texto(a))): continue
        url = link(base,a.get('href'))
        p = a.find_parent(['p','li'])
        titulo = texto(p) if p else texto(a)
        if not url: continue
        ano = re.search(r'20\d{2}',texto(a))
        if ano and int(ano[0]) < hoje().year-1: continue
        yield item(titulo,url,'PREX')


def prppg(soup,base):
    for tr in raiz(soup).select('tr'):
        tds=tr.find_all('td',recursive=False)
        if len(tds)<2: continue
        a=tds[0].find('a',href=True)
        if not a: continue
        titulo,url=texto(tds[0]),link(base,a['href'])
        status=normalizar(texto(tds[1]))
        if not url or not titulo: continue
        if 'encerrado' in status: continue # arquivo histórico gigantesco
        yield item(titulo,url,'PRPPG',situacao_fonte='em-andamento' if 'andamento' in status else None)


def cnpq(soup,base):
    for a in raiz(soup).select('h2 a[href], h3 a[href], a.tileHeadline, a.summary'):
        titulo,url=texto(a),link(base,a.get('href'))
        if not url or not re.search(r'chamada\s+(?:publica\s+)?|edital\s+',normalizar(titulo)): continue
        yield item(titulo,url,'Chamada pública CNPq',situacao_fonte='listada-aberta')


def ccv(soup,base):
    for li in raiz(soup).select('li'):
        titulo=texto(li)
        if li.find('li') or not re.search(r'edital\s*n',normalizar(titulo)): continue
        if len(titulo)>900: continue
        # Muitos concursos compartilham o mesmo portal FCPC; ID local estável por item.
        ident = hashlib.sha256(normalizar(titulo.split(':')[0] + ' ' + (re.search(r'edital\s*n[^,;]{0,65}',normalizar(titulo)) or [''])[0]).encode()).hexdigest()[:20]
        yield item(titulo,base+'#grep-'+ident,'Concurso público',link_publico=base,sem_detalhes=True,situacao_fonte='em-andamento')


def funcap(soup,base):
    for h in raiz(soup).select('h4, h3'):
        titulo=texto(h)
        if not re.search(r'\b(?:edital|chamada|chamamento)\b',normalizar(titulo)): continue
        ano=re.search(r'20\d{2}',titulo)
        if not ano or int(ano[0])<hoje().year-1: continue
        # Procura documento principal até o próximo título, não resultados/adendos.
        for no in h.next_elements:
            if getattr(no,'name',None) in ('h3','h4'): break
            if getattr(no,'name',None)!='a': continue
            u=link(base,no.get('href')); t=normalizar(texto(no))
            if not u or not urlsplit(u).path.lower().endswith('.pdf') or re.search(r'resultado|anexo|adendo|aditivo|retifica|recurso',t): continue
            yield item(titulo,u,'FUNCAP')
            break

PARSERS={'ufc':ufc.parse,'prex':prex,'prograd':wordpress,'prae':wordpress,'prppg':prppg,'ccv':ccv,'cnpq':cnpq,'funcap':funcap}


def coletar(web, chave, url, limite):
    soup,base=web.html(url)
    itens=list({i['url']:i for i in PARSERS[chave](soup,base)}.values())
    if not itens: raise ValueError('Nenhum item reconhecido (lista vazia ou layout alterado); coleta não confirmada')
    return itens[:limite]
