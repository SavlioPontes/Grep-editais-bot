"""Telegram Bot API: transporte, notificações e navegação por callbacks."""
import logging
import os
import time
import httpx
from database import repository as db
from services.filters import corresponde
from bot import preferences, ui

log = logging.getLogger(__name__)


class TelegramError(RuntimeError):
    pass


def api(token, method, payload, client=None, timeout=20):
    try:
        response = (client or httpx).post(
            f'https://api.telegram.org/bot{token}/{method}', json=payload, timeout=timeout)
        try:
            data = response.json()
        except ValueError:
            raise TelegramError(f'{method}: resposta inválida (HTTP {response.status_code})') from None
        if response.status_code != 200 or not data.get('ok'):
            # Never log URLs, tokens, or arbitrary server response bodies.
            if method == 'editMessageText' and 'message is not modified' in data.get('description', '').lower():
                return None
            raise TelegramError(f'{method}: HTTP {response.status_code}')
        return data.get('result')
    except httpx.HTTPError as exc:
        raise TelegramError(f'{method}: {type(exc).__name__}') from None


def payload(chat, text, markup=None):
    result = {'chat_id': chat, 'text': text, 'parse_mode': 'HTML',
              'link_preview_options': {'is_disabled': True}}
    if markup is not None: result['reply_markup'] = markup
    return result


def mensagem(item, tipo='novo'):
    return ui.detail(item, event=tipo).text


def enviar(token, chat, texto, client=None, markup=None):
    return api(token, 'sendMessage', payload(chat, texto, markup), client)


def notificar(config):
    token = os.getenv('TELEGRAM_BOT_TOKEN', '').strip()
    chat = os.getenv('TELEGRAM_CHAT_ID', '').strip()
    if not token or not chat:
        log.info('Telegram não configurado; eventos continuam no banco.')
        return 0
    prefs = preferences.carregar(chat, config)
    if not prefs['alertas']:
        log.info('Alertas pausados pelo usuário.')
        return 0
    pendentes = db.pendentes(chat)
    enviados = 0
    with httpx.Client() as client:
        for item in db.listar_oportunidades():
            tipo = pendentes.get((item['id'], item['versao']))
            if not tipo or not item['fonte_ativa']: continue
            if not preferences.aceita_fonte(item, prefs) or not corresponde(item, prefs['filtros']): continue
            if tipo == 'atualizacao' and not prefs['atualizacoes']: continue
            tela = ui.detail(item, event=tipo)
            try:
                enviar(token, chat, tela.text, client, markup=tela.markup)
            except RuntimeError as exc:
                log.warning('%s; será tentado novamente no próximo ciclo.', exc)
                break
            db.registrar_envio(item['id'], chat, item['versao'])
            enviados += 1
            if enviados >= config['max_notificacoes_por_ciclo']: break
    return enviados


def responder_comando(texto, config):
    """Compatibilidade com chamadas existentes que só precisam do texto."""
    return ui.command(texto, os.getenv('TELEGRAM_CHAT_ID', ''), config).text


def registrar_menu(token, client):
    api(token, 'setMyCommands', {'commands': [{'command': c, 'description': d} for c,d in ui.COMMANDS]}, client)
    api(token, 'setChatMenuButton', {'menu_button': {'type': 'commands'}}, client)


def processar_update(update, token, chat, config, client):
    """Aceita exclusivamente o chat autorizado. Retorna após uma ação de interface."""
    callback = update.get('callback_query')
    if callback:
        msg = callback.get('message') or {}
        if str(msg.get('chat', {}).get('id')) != str(chat): return
        # Confirm the tap promptly, even if subsequent rendering fails.
        try:
            api(token, 'answerCallbackQuery', {'callback_query_id': callback['id']}, client)
        except TelegramError as exc:
            log.warning('Callback não confirmado: %s', exc)
        try:
            tela = ui.route(callback.get('data', ''), chat, config)
        except (ValueError, IndexError):
            tela = ui.home()
        data = payload(chat, tela.text, tela.markup)
        data['message_id'] = msg['message_id']
        try:
            api(token, 'editMessageText', data, client)
        except TelegramError:
            enviar(token, chat, tela.text, client, markup=tela.markup)
        return
    msg = update.get('message') or {}
    if str(msg.get('chat', {}).get('id')) != str(chat): return
    texto = msg.get('text')
    if not texto or not texto.strip(): return
    if texto.split()[0].split('@')[0].lower() in ('/start', '/menu'):
        enviar(token, chat, '📡 <b>Grep Editais</b> · Menu rápido disponível abaixo.', client, markup=ui.HOME_KEYBOARD)
    tela = ui.command(texto, chat, config)
    enviar(token, chat, tela.text, client, markup=tela.markup)


def rodar_comandos(carregar_config):
    token = os.getenv('TELEGRAM_BOT_TOKEN', '').strip()
    chat = os.getenv('TELEGRAM_CHAT_ID', '').strip()
    if not token or not chat: raise RuntimeError('Configure o Telegram em .env')
    offset = None
    with httpx.Client() as client:
        try:
            registrar_menu(token, client)
        except TelegramError as exc:
            log.warning('Menu de comandos não registrado: %s', exc)
        log.info('Interface do Telegram ativa. Use /start para abrir o menu.')
        while True:
            try:
                data = {'timeout': 25, 'allowed_updates': ['message', 'callback_query']}
                if offset is not None: data['offset'] = offset
                updates = api(token, 'getUpdates', data, client, timeout=35) or []
                for update in updates:
                    offset = update['update_id'] + 1
                    try:
                        processar_update(update, token, chat, carregar_config(), client)
                    except Exception as exc:
                        # An invalid/failed interaction must not terminate polling.
                        log.warning('Interação não concluída (%s).', type(exc).__name__)
            except (TelegramError, ValueError) as exc:
                log.warning('Polling indisponível (%s); nova tentativa em 10 s.', type(exc).__name__)
                time.sleep(10)
