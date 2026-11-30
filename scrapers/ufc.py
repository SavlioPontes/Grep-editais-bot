from scrapers.common import item, link, texto, Web

URL = 'https://ufcinforma.ufc.br/pt/marcador/editais'


def parse(soup, base):
    for a in soup.select('.ufc-block-latest-news a[href*="/pt/noticias/"]'):
        spans = a.find_all('span')
        url = link(base, a.get('href'))
        if len(spans)>=2 and url and texto(spans[1]):
            yield item(texto(spans[1]),url,texto(spans[0]))


def coletar_editais():
    with Web({}) as web:
        soup, base = web.html(URL)
        return list({i['url']:i for i in parse(soup,base)}.values())


if __name__ == '__main__':
    for i in coletar_editais(): print(i)
