import sqlite3
import hashlib
import json
from contextlib import contextmanager, closing
from database import init_db
from services.classifier import classificar
from services.deadline import data_publicacao, extrair, situacao


@contextmanager
def conectar():
    with closing(sqlite3.connect(init_db.DB_PATH,timeout=15)) as c, c:
        c.row_factory=sqlite3.Row
        c.execute('PRAGMA foreign_keys=ON')
        yield c


def fontes():
    with conectar() as c:
        return {r['nome']:dict(r) for r in c.execute('SELECT * FROM fontes')}


def ativar_fontes(nomes):
    with conectar() as c:
        c.execute('UPDATE fontes SET ativo=0')
        c.executemany('UPDATE fontes SET ativo=1 WHERE nome=?',[(n,) for n in nomes])


def buscar(url):
    with conectar() as c:
        r=c.execute('SELECT * FROM oportunidades WHERE url=?',(url,)).fetchone()
        return dict(r) if r else None


def _tags(c, id_, tags):
    c.execute('DELETE FROM oportunidade_tags WHERE oportunidade_id=?',(id_,))
    for tag in tags:
        cur=c.execute('INSERT INTO oportunidade_tags(oportunidade_id,tag_id) SELECT ?,id FROM tags WHERE nome=?',(id_,tag))
        if cur.rowcount!=1: raise ValueError(f'Tag não cadastrada: {tag}')


def salvar_coleta(fonte, itens, extras=()):
    """Transação por fonte. Primeira coleta bem-sucedida não gera eventos."""
    contagem={'novos':0,'atualizados':0,'historico':0}
    with conectar() as c:
        fonte_id=fonte['id']
        inicial=c.execute('SELECT 1 FROM coletas_iniciais WHERE fonte_id=?',(fonte_id,)).fetchone() is None
        for bruto in itens:
            antigo=c.execute('SELECT * FROM oportunidades WHERE url=?',(bruto['url'],)).fetchone()
            antigo=dict(antigo) if antigo else None
            # Não duplicar uma URL presente em mais de uma fonte; mantém a fonte original.
            if antigo and antigo['fonte_id']!=fonte_id: continue
            item=dict(antigo or {})
            item.update(titulo=bruto['titulo'],url=bruto['url'],rotulo_original=bruto.get('rotulo',''),situacao_fonte=bruto.get('situacao_fonte'),link_publico=bruto.get('link_publico',bruto['url']))
            if bruto.get('detalhes_ok'):
                item.update(resumo=bruto.get('resumo') or '',publicado_em=bruto.get('publicado_em') or item.get('publicado_em'),detalhes_ok=1)
            elif not antigo:
                item.update(resumo='',publicado_em=bruto.get('publicado_em'),detalhes_ok=0)
            # Não apagar prazo conhecido por falha de rede: usa conteúdo armazenado.
            item.update(extrair(item['titulo'],item['rotulo_original'],item.get('resumo') or '',data_publicacao(item.get('publicado_em'))))
            tags=classificar(item['titulo'],item['rotulo_original'],item.get('resumo') or '',extras)
            assinatura=hashlib.sha256(json.dumps([item.get(k) for k in ('titulo','inscricoes_de','inscricoes_ate','situacao_fonte')],ensure_ascii=False).encode()).hexdigest()
            evento=None
            if antigo:
                versao=antigo['versao']
                if antigo['hash_conteudo'] and antigo['hash_conteudo']!=assinatura:
                    versao+=1; contagem['atualizados']+=1
                    if not inicial: evento='atualizacao'
                id_=antigo['id']
            else:
                versao=1
                contagem['novos']+=1
                if inicial: contagem['historico']+=1
                else: evento='novo'
                id_=c.execute('INSERT INTO oportunidades(fonte_id,titulo,url) VALUES (?,?,?)',(fonte_id,item['titulo'],item['url'])).lastrowid
            campos=['titulo','rotulo_original','resumo','publicado_em','inscricoes_de','inscricoes_ate','prazo_evidencia','prazo_origem','situacao_fonte','detalhes_ok','link_publico']
            c.execute('UPDATE oportunidades SET '+','.join(k+'=?' for k in campos)+',hash_conteudo=?,versao=?,ultima_coleta=CURRENT_TIMESTAMP WHERE id=?', [item.get(k) for k in campos]+[assinatura,versao,id_])
            if bruto.get('detalhes_ok'): c.execute('UPDATE oportunidades SET detalhes_em=CURRENT_TIMESTAMP WHERE id=?',(id_,))
            _tags(c,id_,tags)
            if evento: c.execute('INSERT OR IGNORE INTO eventos(oportunidade_id,versao,tipo) VALUES (?,?,?)',(id_,versao,evento))
        c.execute('INSERT OR IGNORE INTO coletas_iniciais(fonte_id) VALUES (?)',(fonte_id,))
        c.execute('UPDATE fontes SET ultima_coleta=CURRENT_TIMESTAMP WHERE id=?',(fonte_id,))
    return contagem


def listar_oportunidades():
    with conectar() as c:
        rows=c.execute('''SELECT o.*,f.nome AS fonte,f.instituicao, f.ativo AS fonte_ativa,
          (SELECT GROUP_CONCAT(t.nome) FROM oportunidade_tags ot JOIN tags t ON t.id=ot.tag_id WHERE ot.oportunidade_id=o.id) AS tags
          FROM oportunidades o JOIN fontes f ON f.id=o.fonte_id ORDER BY COALESCE(o.publicado_em,o.primeira_coleta) DESC,o.id DESC''').fetchall()
    return [dict(r, tags=(r['tags'] or '').split(',') if r['tags'] else [], situacao=situacao(dict(r))) for r in rows]


def pendentes(chat):
    with conectar() as c:
        rows=c.execute('''SELECT e.oportunidade_id,e.versao,e.tipo FROM eventos e
          JOIN oportunidades o ON o.id=e.oportunidade_id AND o.versao=e.versao
          WHERE NOT EXISTS (SELECT 1 FROM notificacoes n WHERE n.oportunidade_id=e.oportunidade_id AND n.versao=e.versao AND n.chat_id=?)
          ORDER BY e.criado_em,e.oportunidade_id''',(str(chat),)).fetchall()
    return {(r['oportunidade_id'],r['versao']):r['tipo'] for r in rows}


def registrar_envio(id_,chat,versao):
    with conectar() as c:
        c.execute('INSERT OR IGNORE INTO notificacoes(oportunidade_id,chat_id,versao) VALUES (?,?,?)',(id_,str(chat),versao))
