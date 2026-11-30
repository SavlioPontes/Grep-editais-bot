"""Preferências do chat, compartilhadas entre os processos de consulta e coleta."""
import json
from copy import deepcopy
from database import repository as db
from database.init_db import carregar_tags


def carregar(chat, config):
    filtros = deepcopy(config['filtros'])
    prefs = {'filtros': filtros, 'fontes': [], 'alertas': True,
             'atualizacoes': config.get('notificar_atualizacoes', True)}
    with db.conectar() as c:
        row = c.execute('SELECT dados FROM preferencias_chat WHERE chat_id=?', (str(chat),)).fetchone()
    if row:
        dados = json.loads(row['dados'])
        filtros.update(dados.get('filtros', {}))
        prefs.update({k: v for k, v in dados.items() if k != 'filtros'})
    validas = set(carregar_tags())
    for k in ('tags_qualquer', 'tags_todas', 'tags_excluir'):
        filtros[k] = [t for t in filtros.get(k, []) if t in validas]
    return prefs


def salvar(chat, prefs):
    with db.conectar() as c:
        c.execute('INSERT INTO preferencias_chat(chat_id,dados) VALUES (?,?) '
                  'ON CONFLICT(chat_id) DO UPDATE SET dados=excluded.dados',
                  (str(chat), json.dumps(prefs, ensure_ascii=False)))


def restaurar(chat):
    with db.conectar() as c:
        c.execute('DELETE FROM preferencias_chat WHERE chat_id=?', (str(chat),))


def aceita_fonte(item, prefs):
    return not prefs['fontes'] or item['fonte'] in prefs['fontes']
