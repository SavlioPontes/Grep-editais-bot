import os
import sqlite3
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch
from bs4 import BeautifulSoup
import httpx
from database import init_db, repository as db
from services.deadline import extrair, situacao, data_publicacao
from services.classifier import classificar
from services.filters import corresponde
from services.telegram import notificar, responder_comando
from scrapers.sources import PARSERS, NOMES, coletar
from scrapers.common import Web, extrair_detalhes
from main import config, ciclo


class Datas(unittest.TestCase):
    def test_explicito(self):
        self.assertEqual(extrair('Inscrições até 11 de janeiro de 2027')['inscricoes_ate'],'2027-01-11')
    def test_ano_ausente(self):
        self.assertIsNone(extrair('Inscrições até 9 de dezembro')['inscricoes_ate'])
        self.assertEqual(extrair('Inscrições até 9 de dezembro',publicado=date(2026,11,25))['inscricoes_ate'],'2026-12-09')
    def test_virada(self):
        self.assertEqual(extrair('Inscrições até 11 de janeiro',publicado=date(2026,12,20))['inscricoes_ate'],'2027-01-11')
    def test_intervalos(self):
        x=extrair('Inscrições de 23 a 29 de outubro',publicado=date(2026,10,20))
        self.assertEqual((x['inscricoes_de'],x['inscricoes_ate']),('2026-10-23','2026-10-29'))
        self.assertEqual(situacao(x,date(2026,10,22)),'futuro')
        self.assertEqual(situacao(x,date(2026,10,29)),'aberto')
        self.assertEqual(situacao(x,date(2026,10,30)),'encerrado')
        self.assertEqual(extrair('Período de inscrição 01/12/2026 a 15/12/2026')['inscricoes_ate'],'2026-12-15')
    def test_conflito(self):
        self.assertIsNone(extrair('Inscrições até 10/12/2026',corpo='Inscrições até 12/12/2026')['inscricoes_ate'])
    def test_publicacao(self):
        self.assertEqual(data_publicacao('Quarta, 04 novembro 2026 18:04'),date(2026,11,4))
        self.assertEqual(data_publicacao('Data da publicação: 28 de outubro de 2026'),date(2026,10,28))
    def test_classificacao(self):
        self.assertEqual(set(classificar('Prêmio UFC de Jornalismo; tema do concurso')),{'premiacao'})
        self.assertTrue({'bolsa','extensao'}.issubset(classificar('Seleção de bolsistas',resumo='Projetos de extensão')))


FIXTURES={
'ufc':'<div class="ufc-block-latest-news"><a href="/pt/noticias/a"><span>Rótulo</span><span>Edital A</span></a></div>',
'prex':'<main><p><a href="/a.pdf">Edital nº 09/2026/PREX</a> – Seleção de bolsas</p></main>',
'prograd':'<main><h2><a href="/a">Edital 01/2026</a></h2><h2><a href="/b">Edital 02/2026</a></h2></main>',
'prae':'<main><h2><a href="/a">Auxílio Ingressante</a></h2></main>',
'prppg':'<main><table><tr><td><a href="/a">Chamada Pública</a></td><td>Em Andamento</td></tr><tr><td><a href="/b">Edital</a></td><td>Encerrado</td></tr></table></main>',
'ccv':'<main><ul><li>Cargo A: Edital nº 01/2026 <a href="/portal">FCPC</a></li><li>Cargo B: Edital nº 02/2026 <a href="/portal">FCPC</a></li></ul></main>',
'cnpq':'<main><h2><a href="/a">Chamada Pública CNPq Nº 36/2026</a></h2></main>',
'funcap':'<main><h4>EDITAL Nº 11/2026 PROGRAMA EJ-CE</h4><a href="/portal">Acesso</a><a href="/a.pdf">Edital principal</a><h4>Outro</h4></main>'}


class Scrapers(unittest.TestCase):
    def test_todos(self):
        for chave,html in FIXTURES.items():
            with self.subTest(chave=chave):
                with patch('scrapers.sources.hoje',return_value=date(2026,11,30)):
                    itens=list(PARSERS[chave](BeautifulSoup(html,'html.parser'),'https://example.com/lista'))
                self.assertEqual(len(itens),2 if chave in ('prograd','ccv') else 1)
                self.assertEqual(len({i['url'] for i in itens}),len(itens))
    def test_html_detalhes(self):
        html='<meta property="article:published_time" content="2026-11-04T18:04:00-03:00"><article><p>As inscrições são gratuitas e ocorrem de 5 de novembro de 2026 a 11 de janeiro de 2027.</p></article>'
        with Web({'pausa_requisicoes_segundos':0},httpx.MockTransport(lambda r:httpx.Response(200,text=html))) as web:
            x=extrair_detalhes(web,'https://example.com/a')
        self.assertEqual(x['publicado_em'],'2026-11-04'); self.assertIn('inscrições',x['resumo'])
    def test_vazio(self):
        with Web({'pausa_requisicoes_segundos':0},httpx.MockTransport(lambda r:httpx.Response(200,text='<html></html>'))) as web:
            with self.assertRaises(ValueError): coletar(web,'ufc','https://example.com/a',10)


class Banco(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.patch=patch.object(init_db,'DB_PATH',Path(self.tmp.name)/'test.db');self.patch.start()
        init_db.inicializar_banco()
        self.fonte=db.fontes()[NOMES['ufc']]
        db.ativar_fontes([NOMES['ufc']])
    def tearDown(self): self.patch.stop();self.tmp.cleanup()
    def item(self,slug='a',titulo='Seleção de bolsistas'):
        return {'titulo':titulo,'url':f'https://example.com/{slug}','rotulo':'','detalhes_ok':1,'publicado_em':'2026-11-04','resumo':''}
    def test_baseline_dedup_versao(self):
        a=self.item(); b=self.item('b')
        self.assertEqual(db.salvar_coleta(self.fonte,[a])['historico'],1)
        self.assertFalse(db.pendentes('1'))
        self.assertEqual(db.salvar_coleta(self.fonte,[a])['novos'],0)
        db.salvar_coleta(self.fonte,[a,b]); self.assertEqual(len(db.pendentes('1')),1)
        i=db.buscar(b['url']); db.registrar_envio(i['id'],'1',i['versao']); self.assertFalse(db.pendentes('1'))
        db.salvar_coleta(self.fonte,[self.item('b','Seleção de bolsistas — prazo alterado')])
        self.assertEqual(db.buscar(b['url'])['versao'],2); self.assertEqual(list(db.pendentes('1').values()),['atualizacao'])
    def test_filtro(self):
        db.salvar_coleta(self.fonte,[self.item()]); i=db.listar_oportunidades()[0]
        self.assertTrue(corresponde(i,{'tags_todas':['bolsa']}))
        self.assertFalse(corresponde(i,{'tags_excluir':['bolsa']}))
    def test_notificar_retry(self):
        db.salvar_coleta(self.fonte,[self.item()]); db.salvar_coleta(self.fonte,[self.item('b')])
        with patch.dict(os.environ,{'TELEGRAM_BOT_TOKEN':'fake','TELEGRAM_CHAT_ID':'1'}):
            with patch('services.telegram.enviar',side_effect=RuntimeError('simulado')):
                self.assertEqual(notificar(config()),0)
            with patch('services.telegram.enviar') as envio:
                self.assertEqual(notificar(config()),1); self.assertEqual(notificar(config()),0); self.assertEqual(envio.call_count,1)
        self.assertIn('oportunidades',responder_comando('/editais bolsa',config()))
    def test_ciclo_mock(self):
        html=FIXTURES['ufc']
        detalhes='<article><time datetime="2026-11-04"></time><p>Inscrições de 5 de novembro de 2026 a 11 de janeiro de 2027.</p></article>'
        transport=httpx.MockTransport(lambda r:httpx.Response(200,text=html if 'marcador' in r.url.path else detalhes))
        c=config(); c['pausa_requisicoes_segundos']=0
        with patch('main.Web',side_effect=lambda conf: Web(conf,transport)):
            self.assertEqual(ciclo(c,['ufc'],True),0)
            self.assertEqual(ciclo(c,['ufc'],True),0)
        self.assertEqual(len(db.listar_oportunidades()),1)
        self.assertEqual(db.listar_oportunidades()[0]['inscricoes_ate'],'2027-01-11')

if __name__=='__main__': unittest.main()
