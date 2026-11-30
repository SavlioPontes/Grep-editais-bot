import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import httpx
from bot import preferences, ui
from database import init_db, repository as db
from main import config
from services.telegram import notificar, processar_update, registrar_menu
from scrapers.sources import NOMES


class Interface(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_patch = patch.object(init_db, 'DB_PATH', Path(self.tmp.name) / 'test.db')
        self.db_patch.start()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(self.db_patch.stop)
        init_db.inicializar_banco()
        db.ativar_fontes([NOMES['ufc'], NOMES['prex']])
        self.cfg = config()
        self.chat = '123'
        self.fonte = db.fontes()[NOMES['ufc']]

    def item(self, i):
        return {'titulo': f'Seleção de bolsistas & <teste> {i}', 'url': f'https://example.org/{i}',
                'rotulo': '', 'detalhes_ok': 1, 'publicado_em': '2026-11-30', 'resumo': 'Inscrições até 15 de dezembro de 2026.'}

    def test_preferencias_persistem_e_restauram(self):
        ui.route('pclear', self.chat, self.cfg)
        ui.route('toggle:bolsa:0', self.chat, self.cfg)
        ui.route('toggle:extensao:0', self.chat, self.cfg)
        ui.route('pmode', self.chat, self.cfg)
        prefs = preferences.carregar(self.chat, self.cfg)
        self.assertEqual(prefs['filtros']['tags_todas'], ['bolsa', 'extensao'])
        self.assertEqual(prefs['filtros']['tags_qualquer'], [])
        self.assertNotEqual(preferences.carregar('456', self.cfg), prefs)
        ui.route('preset', self.chat, self.cfg)
        self.assertEqual(preferences.carregar(self.chat, self.cfg)['filtros'], self.cfg['filtros'])

    def test_paginacao_e_html(self):
        db.salvar_coleta(self.fonte, [self.item(i) for i in range(9)])
        first = ui.route('list:all:0', self.chat, self.cfg)
        second = ui.route('list:all:1', self.chat, self.cfg)
        self.assertIn('Página 1/3', first.text)
        self.assertIn('Página 2/3', second.text)
        self.assertIn('&lt;teste&gt;', first.text)
        self.assertNotIn('<teste>', first.text)
        self.assertIn('UFC Informa', first.text)
        action = first.rows[0][0]['callback_data']
        detalhe = ui.route(action, self.chat, self.cfg)
        self.assertTrue(detalhe.rows[0][0]['url'].startswith('https://example.org/'))
        self.assertEqual(detalhe.rows[-1][0]['callback_data'], 'list:all:0')

    def test_consulta_nao_altera_preferencias(self):
        before = preferences.carregar(self.chat, self.cfg)
        ui.command('/editais bolsa extensao', self.chat, self.cfg)
        ui.route('list:t.bolsa:0', self.chat, self.cfg)
        self.assertEqual(preferences.carregar(self.chat, self.cfg), before)

    def test_fontes_e_alertas(self):
        db.salvar_coleta(self.fonte, [self.item(0)])
        db.salvar_coleta(self.fonte, [self.item(1)])
        sid = db.fontes()[NOMES['prex']]['id']
        ui.route(f'ps:{sid}', self.chat, self.cfg)
        with patch.dict(os.environ, {'TELEGRAM_BOT_TOKEN': 'fake', 'TELEGRAM_CHAT_ID': self.chat}):
            with patch('services.telegram.enviar') as send:
                self.assertEqual(notificar(self.cfg), 0)
                ui.route('psall', self.chat, self.cfg)
                ui.route('palert', self.chat, self.cfg)
                self.assertEqual(notificar(self.cfg), 0)
                ui.route('palert', self.chat, self.cfg)
                self.assertEqual(notificar(self.cfg), 1)
                self.assertEqual(notificar(self.cfg), 0)
                self.assertEqual(send.call_count, 1)
                self.assertIn('inline_keyboard', send.call_args.kwargs['markup'])

    def test_telegram_callbacks_e_menu(self):
        import json
        calls = []
        def handler(request):
            calls.append((request.url.path.rsplit('/', 1)[-1], json.loads(request.content)))
            return httpx.Response(200, json={'ok': True, 'result': True})
        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            registrar_menu('fake', client)
            self.assertEqual([c[0] for c in calls], ['setMyCommands','setChatMenuButton'])
            processar_update({'message': {'chat': {'id': 123}, 'text': '/start'}}, 'fake', self.chat, self.cfg, client)
            self.assertIn('keyboard', calls[-2][1]['reply_markup'])
            self.assertIn('inline_keyboard', calls[-1][1]['reply_markup'])
            calls.clear()
            event = {'callback_query': {'id':'x','data':'prefs','message':{'chat':{'id':123},'message_id':7}}}
            processar_update(event,'fake',self.chat,self.cfg,client)
            self.assertEqual([c[0] for c in calls], ['answerCallbackQuery','editMessageText'])
            self.assertEqual(calls[-1][1]['message_id'], 7)
            calls.clear()
            event['callback_query']['message']['chat']['id'] = 999
            processar_update(event,'fake',self.chat,self.cfg,client)
            self.assertFalse(calls)

    def test_telas_e_limites(self):
        screens = ['home','explore','prefs','sources','status','help','ptags','psources','pstatus','btags','bsources']
        screens += [f'{mode}:{group}' for mode in ('ptag','btag') for group in set(r['grupo'] for r in init_db.carregar_tags().values())]
        for action in screens:
            tela = ui.route(action, self.chat, self.cfg)
            self.assertLessEqual(len(tela.text), 4096)
            for row in tela.rows:
                for b in row:
                    if 'callback_data' in b: self.assertLessEqual(len(b['callback_data'].encode()), 64)


if __name__ == '__main__': unittest.main()
