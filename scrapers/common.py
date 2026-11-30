import logging
import re
import time
from urllib.parse import urljoin, urlsplit, urlunsplit
from io import BytesIO
import httpx
from bs4 import BeautifulSoup
from services.deadline import data_publicacao

log = logging.getLogger(__name__)


def texto(no):
    return ' '.join(no.stripped_strings) if no else ''


def link(base, href):
    u = urlsplit(urljoin(base, href or ''))
    if u.scheme not in ('http','https') or not u.netloc or not href or href.startswith('#'):
        return None
    return urlunsplit((u.scheme,u.netloc,u.path,u.query,''))


def item(titulo, url, rotulo='', **kw):
    return dict(titulo=titulo, url=url, rotulo=rotulo, **kw)


class Web:
    def __init__(self, settings, transport=None):
        self.settings = settings
        self.client = httpx.Client(timeout=20, follow_redirects=True, transport=transport,
                                   headers={'User-Agent':'GrepEditais/1.0 (monitoramento pessoal de editais)'})
    def __enter__(self): return self
    def __exit__(self,*args): self.client.close()
    def get(self,url):
        time.sleep(self.settings.get('pausa_requisicoes_segundos',0.5))
        # Limite inclusive para PDFs; não carregar arquivos arbitrariamente grandes.
        with self.client.stream('GET',url) as r:
            r.raise_for_status()
            dados=bytearray()
            for parte in r.iter_bytes():
                dados.extend(parte)
                if len(dados)>12*1024*1024: raise ValueError('Documento maior que 12 MiB')
            return bytes(dados), str(r.url), r.headers.get('content-type','')
    def html(self,url):
        dados, base, tipo = self.get(url)
        if dados.startswith(b'%PDF'): raise ValueError('Esperava HTML')
        return BeautifulSoup(dados,'html.parser',from_encoding='utf-8'), base


def conteudo(soup):
    return soup.select_one('.entry-content, .post-content, .ufc-news-content, #content-core, article, main, #conteudo, #content')


def extrair_detalhes(web, url):
    if not web.settings.get('ler_pdf',True) and urlsplit(url).path.lower().endswith('.pdf'):
        return {'resumo':'', 'publicado_em':None, 'detalhes_ok':1}
    dados, base, tipo = web.get(url)
    if dados.startswith(b'%PDF') or 'application/pdf' in tipo:
        if not web.settings.get('ler_pdf',True): return {'resumo':'','publicado_em':None,'detalhes_ok':1}
        from pypdf import PdfReader
        pdf = PdfReader(BytesIO(dados))
        corpo = '\n'.join(p.extract_text() or '' for p in pdf.pages[:12])[:30000]
        if not corpo.strip(): raise ValueError('PDF sem texto extraível (OCR não implementado)')
        return {'resumo':corpo,'publicado_em':None,'detalhes_ok':1}
    soup = BeautifulSoup(dados,'html.parser',from_encoding='utf-8')
    pub = None
    for seletor in ['meta[property="article:published_time"]','meta[itemprop="datePublished"]','time[datetime]','[itemprop="datePublished"]']:
        no = soup.select_one(seletor)
        if no:
            pub = data_publicacao(no.get('content') or no.get('datetime') or texto(no))
            if pub: break
    raiz = conteudo(soup)
    if raiz is None: raise ValueError('Conteúdo da notícia não localizado')
    # Alguns portais põem a data no cabeçalho, fora do article.
    if not pub:
        cabecalho = ' '.join(soup.stripped_strings)[:2500]
        m = re.search(r'(?:data da publica[cç][aã]o\s*:\s*|(?:segunda|ter[cç]a|quarta|quinta|sexta|s[aá]bado|domingo)(?:-feira)?,\s*)[^.]{0,75}',cabecalho,re.I)
        if m: pub = data_publicacao(m[0])
    for no in raiz.select('script,style,nav,footer,aside,form,.related-posts,.sharedaddy'): no.decompose()
    ps = raiz.select('p, li, tr')
    corpo = '\n'.join(texto(p) for p in ps if texto(p)) if ps else raiz.get_text(' ',strip=True)
    if not corpo.strip(): raise ValueError('Conteúdo vazio')
    return {'resumo':corpo[:30000], 'publicado_em':pub.isoformat() if pub else None, 'detalhes_ok':1}
