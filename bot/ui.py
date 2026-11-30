"""Telas nativas do Telegram. Nenhuma requisição HTTP é feita neste módulo."""
from dataclasses import dataclass
from html import escape
from urllib.parse import urlsplit
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from database import repository as db
from database.init_db import carregar_tags
from services.filters import corresponde
from bot import preferences

COMMANDS = [
    ('start', 'Abrir menu principal'), ('editais', 'Explorar oportunidades'),
    ('filtros', 'Configurar interesses e alertas'), ('fontes', 'Consultar fontes monitoradas'),
    ('status', 'Ver situação do monitor'), ('ajuda', 'Como usar o bot'),
]
HOME_KEYBOARD = {'keyboard': [[{'text': '🔎 Explorar'}, {'text': '⚙️ Preferências'}],
                              [{'text': '🏛 Fontes'}, {'text': '📊 Status'}]],
                 'resize_keyboard': True, 'is_persistent': True,
                 'input_field_placeholder': 'Escolha uma opção ou digite /menu'}
GROUPS = {'tipo': 'Tipos de oportunidade', 'area_academica': 'Áreas acadêmicas',
          'area_tematica': 'Temas', 'publico': 'Público-alvo', 'publico_alvo': 'Público-alvo'}
STATUS = {'aberto': '🟢 Inscrições abertas', 'futuro': '🔵 Inscrições futuras',
          'encerrado': '🔴 Encerrado', 'indeterminado': '⚪ Situação a confirmar'}
SOURCE = {'UFC - Portal de Editais': ('📰', 'UFC Informa'), 'UFC - PREX': ('🤝', 'UFC · Extensão'),
          'UFC - PROGRAD': ('🎓', 'UFC · Graduação'), 'UFC - PRPPG': ('🔬', 'UFC · Pesquisa e pós-graduação'),
          'UFC - PRAE': ('🫂', 'UFC · Assistência estudantil'), 'UFC - CCV': ('📋', 'UFC · Concursos'),
          'CNPq - Chamadas Públicas': ('🔬', 'CNPq · Chamadas públicas'),
          'FUNCAP - Editais e Chamadas': ('💡', 'FUNCAP · Pesquisa e inovação')}
LABELS = {'estagio':'Estágio','selecao':'Seleção','premiacao':'Premiação','auxilio':'Auxílio',
          'contratacao':'Contratação','intercambio':'Intercâmbio','transferencia':'Transferência',
          'extensao':'Extensão','inovacao':'Inovação','assistencia-estudantil':'Assistência estudantil',
          'tecnologia':'Tecnologia','inteligencia-artificial':'Inteligência artificial','saude':'Saúde',
          'graduacao':'Graduação','pos-graduacao':'Pós-graduação','concurso-publico':'Concurso público',
          'chamada-publica':'Chamada pública','pessoas-juridicas':'Pessoas jurídicas'}
PAGE_SIZE = 4


def tag_label(t):
    return LABELS.get(t, t.replace('-', ' ').capitalize())


def source_label(n):
    icon, label = SOURCE.get(n, ('🏛', n))
    return f'{icon} {label}'


def e(value):
    return escape(str(value or ''), quote=True)


def short(s, n):
    s = ' '.join(str(s or '').split())
    return s if len(s) <= n else s[:n-1].rstrip() + '…'


def date_label(s):
    if not s: return 'Não identificado'
    try: return datetime.fromisoformat(s).strftime('%d/%m/%Y')
    except ValueError: return 'Não identificado'


def local_time(s):
    if not s: return 'Ainda sem coleta bem-sucedida'
    try:
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None: dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(ZoneInfo('America/Fortaleza')).strftime('%d/%m/%Y às %H:%M')
    except ValueError: return 'Horário indisponível'


def button(text, callback):
    if len(callback.encode('utf-8')) > 64:
        raise ValueError('Callback excede limite do Telegram')
    return {'text': text, 'callback_data': callback}


def link_button(text, url):
    try:
        parts = urlsplit(url or '')
        if parts.scheme in ('http', 'https') and parts.netloc:
            return {'text': text, 'url': url}
    except ValueError: pass
    return None


@dataclass
class Screen:
    text: str
    rows: list

    @property
    def markup(self):
        return {'inline_keyboard': self.rows}


def screen(text, rows=(), back='home'):
    return Screen(text, list(rows) + ([[button('‹ Voltar', back), button('⌂ Início', 'home')]] if back != 'home' else [[button('⌂ Menu principal', 'home')]]))


def home():
    return Screen('📡 <b>Grep Editais</b>\n<i>Seu radar de oportunidades acadêmicas.</i>\n\n'
                  'Consulte editais, escolha seus interesses e acompanhe novas publicações sem precisar visitar vários portais.\n\n'
                  '<b>O que você quer fazer?</b>',
                  [[button('🔎 Explorar editais', 'explore')], [button('⚙️ Minhas preferências', 'prefs')],
                   [button('🏛 Fontes', 'sources'), button('📊 Status', 'status')], [button('❔ Ajuda', 'help')]])


def explore():
    return screen('🔎 <b>Explorar oportunidades</b>\n\nEscolha como navegar. Consultar editais não altera seus alertas.',
                  [[button('⭐ Meus interesses', 'list:mine:0')], [button('🗂 Todas as oportunidades', 'list:all:0')],
                   [button('🟢 Inscrições abertas', 'list:aberto:0')], [button('🏷 Por tag', 'btags'), button('🏛 Por fonte', 'bsources')]])


def group_list(prefix, back):
    grupos = list(dict.fromkeys(v['grupo'] for v in carregar_tags().values()))
    return screen('🏷 <b>Escolha uma categoria</b>\n\nAs tags estão organizadas por assunto.',
                  [[button(GROUPS.get(g, g.replace('_', ' ').capitalize()), f'{prefix}:{g}')] for g in grupos], back)


def tags_screen(group, prefs=None, page=0):
    tags = [t for t, r in carregar_tags().items() if r['grupo'] == group]
    pages = max(1, (len(tags)+9)//10); page = min(max(0,page), pages-1)
    rows = []
    selected = set()
    if prefs is not None:
        selected = set(prefs['filtros'].get('tags_qualquer', [])) | set(prefs['filtros'].get('tags_todas', []))
    for t in tags[page*10:(page+1)*10]:
        if prefs is not None:
            rows.append([button(('✅ ' if t in selected else '▫️ ')+tag_label(t), f'toggle:{t}:{page}')])
        else:
            rows.append([button(tag_label(t), f'list:t.{t}:0')])
    nav=[]; prefix='ptag' if prefs is not None else 'btag'
    if page: nav.append(button('‹ Anterior',f'{prefix}:{group}:{page-1}'))
    if page+1<pages: nav.append(button('Próxima ›',f'{prefix}:{group}:{page+1}'))
    if nav: rows.append(nav)
    if prefs is not None:
        rows.append([button('✓ Concluir', 'prefs')])
    return screen(f'🏷 <b>{e(GROUPS.get(group,group))}</b>\n\n'+
                  ('Toque para marcar ou desmarcar. As alterações são salvas imediatamente.' if prefs is not None else 'Selecione uma tag para consultar os editais.'), rows, 'ptags' if prefs is not None else 'btags')


def pref_screen(p):
    f=p['filtros']; tags=f.get('tags_qualquer',[])+f.get('tags_todas',[])
    mode='Todas as tags (E)' if p.get('modo_todas', bool(f.get('tags_todas'))) else 'Qualquer tag (OU)'
    summary=', '.join(tag_label(t) for t in dict.fromkeys(tags)) or 'Sem restrição de tags'
    return screen('⚙️ <b>Minhas preferências</b>\n\n'
                  f"🔔 Alertas: <b>{'Ativados' if p['alertas'] else 'Pausados'}</b>\n"
                  f"🏷 Interesses: {e(short(summary,650))}\n"
                  f"🔀 Combinação: {mode}\n🏛 Fontes: {len(p['fontes']) if p['fontes'] else 'Todas as ativas'}\n\n"
                  'Estas escolhas são persistidas e usadas também pelo monitor automático.',
                  [[button('🏷 Escolher tags', 'ptags')], [button('🏛 Escolher fontes', 'psources'), button('📅 Situação', 'pstatus')],
                   [button('🔀 Alternar E / OU', 'pmode')], [button('🧹 Limpar seleção de tags', 'pclear')],
                   [button('🔕 Pausar alertas' if p['alertas'] else '🔔 Ativar alertas', 'palert')],
                   [button('✅ Receber atualizações' if p['atualizacoes'] else '▫️ Receber atualizações', 'pupdates')],
                   [button('Restaurar padrões', 'preset_confirm')]])


def source_picker(p=None):
    rows=[]
    for s in db.fontes().values():
        if not s['ativo']: continue
        if p is None: rows.append([button(source_label(s['nome']), f"list:s.{s['id']}:0")])
        else:
            rows.append([button(('✅ ' if s['nome'] in p['fontes'] else '▫️ ')+source_label(s['nome']), f"ps:{s['id']}")])
    if p is not None: rows.append([button('Todas as fontes', 'psall'), button('✓ Concluir', 'prefs')])
    return screen('🏛 <b>Escolher fontes</b>\n\n'+('Marque as fontes que quer receber. Nenhuma marcada significa todas as fontes ativas.' if p is not None else 'Selecione uma fonte para consultar suas publicações.'), rows, 'prefs' if p is not None else 'explore')


def status_picker(p):
    selected=p['filtros'].get('situacoes',[])
    return screen('📅 <b>Situação das oportunidades</b>\n\nNenhuma situação marcada significa todas. Prazos estimados precisam ser conferidos na fonte.',
                  [[button(('✅ ' if k in selected else '▫️ ')+v, 'pst:'+k)] for k,v in STATUS.items()]+[[button('✓ Concluir','prefs')]],'prefs')


def item_block(item, compact=False):
    title=short(item['titulo'], 220 if compact else 600)
    tags=' · '.join(tag_label(t) for t in item['tags'][:(4 if compact else 12)]) or 'Sem classificação'
    return (f"<b>{e(title)}</b>\n{e(source_label(item['fonte']))}\n"
            f"{STATUS.get(item['situacao'], STATUS['indeterminado'])} · Prazo: {date_label(item.get('inscricoes_ate'))}\n"
            f"<i>{e(tags)}</i>")


def listing(mode, page, prefs):
    itens=[i for i in db.listar_oportunidades() if i['fonte_ativa']]
    label='Todas as oportunidades'
    if mode=='mine':
        label='Meus interesses'; itens=[i for i in itens if preferences.aceita_fonte(i,prefs) and corresponde(i,prefs['filtros'])]
    elif mode in STATUS:
        label=STATUS[mode]; itens=[i for i in itens if i['situacao']==mode]
    elif mode.startswith('t.'):
        tag=mode[2:]; label=tag_label(tag); itens=[i for i in itens if tag in i['tags']]
    elif mode.startswith('s.'):
        try: sid=int(mode[2:])
        except ValueError: return explore()
        fonte=next((s for s in db.fontes().values() if s['id']==sid),None)
        if not fonte: return explore()
        label=source_label(fonte['nome']); itens=[i for i in itens if i['fonte_id']==sid]
    elif mode!='all': return explore()
    total=len(itens); pages=max(1,(total+PAGE_SIZE-1)//PAGE_SIZE); page=min(max(0,page),pages-1)
    subset=itens[page*PAGE_SIZE:(page+1)*PAGE_SIZE]
    text=f'🔎 <b>{e(label)}</b>\n{total} oportunidades · Página {page+1}/{pages}\n\n'
    rows=[]
    for n,item in enumerate(subset,1):
        text+=f'<b>{page*PAGE_SIZE+n:02d}.</b> '+item_block(item,True)+'\n\n'
        rows.append([button(f'{page*PAGE_SIZE+n:02d} · {short(item["titulo"],43)}',f'd:{item["id"]}:{mode}:{page}')])
    if not subset: text+='Nenhuma oportunidade encontrada. Experimente outra fonte ou tag, ou confira se a coleta já foi executada.'
    nav=[]
    if page: nav.append(button('‹ Anterior',f'list:{mode}:{page-1}'))
    if page+1<pages: nav.append(button('Próxima ›',f'list:{mode}:{page+1}'))
    if nav: rows.append(nav)
    return screen(text.strip(),rows,'explore')


def detail(item, back='explore', event=None):
    title='🔔 <b>Nova oportunidade</b>' if event=='novo' else '🔄 <b>Oportunidade atualizada</b>' if event=='atualizacao' else '📄 <b>Detalhes do edital</b>'
    text=title+'\n\n'+item_block(item)+'\n'
    if item.get('publicado_em'): text+='\nPublicação: '+date_label(item['publicado_em'])
    if item.get('inscricoes_de'): text+='\nInício das inscrições: '+date_label(item['inscricoes_de'])
    if item.get('resumo'):
        text+='\n\n<b>Trecho da publicação</b>\n'+e(short(item['resumo'],900))
    text+='\n\n<i>Prazo e tags estimados automaticamente. Confira as condições e retificações na publicação oficial.</i>'
    link=link_button('↗ Abrir publicação oficial',item.get('link_publico') or item['url'])
    rows=[[link]] if link else []
    return screen(text,rows,back)


def sources_screen():
    rows=[]; blocks=[]
    for s in db.fontes().values():
        blocks.append(f"<b>{e(source_label(s['nome']))}</b>\n{'Coleta habilitada' if s['ativo'] else 'Desabilitada'} · {e(local_time(s['ultima_coleta']))}")
        rows.append([button(source_label(s['nome']),f"source:{s['id']}")])
    return screen('🏛 <b>Fontes monitoradas</b>\n\n'+'\n\n'.join(blocks),rows)


def status_screen(p):
    items=db.listar_oportunidades(); fontes=list(db.fontes().values())
    counts={k:sum(i['situacao']==k for i in items) for k in STATUS}
    return screen('📊 <b>Status do monitor</b>\n\n'
                  f'<b>{len(items)}</b> oportunidades armazenadas\n<b>{sum(bool(s["ativo"]) for s in fontes)}/{len(fontes)}</b> fontes habilitadas\n\n'+
                  '\n'.join(f'{v}: <b>{counts[k]}</b>' for k,v in STATUS.items())+
                  f"\n\nAlertas: {'ativados' if p['alertas'] else 'pausados'}\n<i>Dados do banco local. Uma fonte habilitada não garante que a última tentativa teve sucesso. Consulte Fontes para ver a última coleta bem-sucedida.</i>",[[button('🏛 Ver fontes','sources')]])


def help_screen():
    return screen('❔ <b>Como usar</b>\n\n<b>Explorar</b> — consulte por interesse, tag, fonte ou situação.\n\n'
                  '<b>Preferências</b> — marque tags e fontes para personalizar os alertas. OU aceita qualquer tag; E exige todas. Uma seleção vazia não restringe.\n\n'
                  '<b>Alertas</b> — são enviados pelo processo de monitoramento. Pausar não apaga editais. Ao retomar, eventos pendentes podem chegar.\n\n'
                  'Use os botões ou /menu para voltar. Datas e classificações são estimativas.',[[button('⚙️ Preferências','prefs')]])


def route(action, chat, config):
    p=preferences.carregar(chat,config); parts=action.split(':'); cmd=parts[0]
    if cmd=='home': return home()
    if cmd=='explore': return explore()
    if cmd=='help': return help_screen()
    if cmd=='prefs': return pref_screen(p)
    if cmd=='status': return status_screen(p)
    if cmd=='sources': return sources_screen()
    if cmd=='btags': return group_list('btag','explore')
    if cmd=='ptags': return group_list('ptag','prefs')
    if cmd in ('btag','ptag') and len(parts)>=2: return tags_screen(parts[1],p if cmd=='ptag' else None,int(parts[2]) if len(parts)>2 else 0)
    if cmd=='bsources': return source_picker()
    if cmd=='psources': return source_picker(p)
    if cmd=='pstatus': return status_picker(p)
    if cmd=='list' and len(parts)==3: return listing(parts[1],int(parts[2]),p)
    if cmd=='d' and len(parts)==4:
        item=next((i for i in db.listar_oportunidades() if i['id']==int(parts[1])),None)
        return detail(item,f'list:{parts[2]}:{parts[3]}') if item else explore()
    if cmd=='source' and len(parts)==2:
        s=next((s for s in db.fontes().values() if s['id']==int(parts[1])),None)
        if not s: return sources_screen()
        link=link_button('↗ Visitar portal',s['url'])
        rows=[[button('Ver oportunidades',f"list:s.{s['id']}:0")]]+([[link]] if link else [])
        return screen(f"🏛 <b>{e(source_label(s['nome']))}</b>\n\n{'Coleta habilitada' if s['ativo'] else 'Desabilitada'}\nÚltima coleta bem-sucedida: {e(local_time(s['ultima_coleta']))}",rows,'sources')
    f=p['filtros']
    if cmd=='toggle' and len(parts)>=2 and parts[1] in carregar_tags():
        tag=parts[1]; group=carregar_tags()[tag]['grupo']; key='tags_todas' if p.get('modo_todas',bool(f.get('tags_todas'))) else 'tags_qualquer'
        other='tags_qualquer' if key=='tags_todas' else 'tags_todas'; selected=set(f.get(key,[]))|set(f.get(other,[])); selected.symmetric_difference_update({tag})
        f[key]=sorted(selected); f[other]=[]; preferences.salvar(chat,p); return tags_screen(group,p,int(parts[2]) if len(parts)>2 else 0)
    if cmd=='pmode':
        all_mode=not p.get('modo_todas',bool(f.get('tags_todas'))); p['modo_todas']=all_mode
        tags=sorted(set(f.get('tags_qualquer',[]))|set(f.get('tags_todas',[])))
        f['tags_todas']=tags if all_mode else []; f['tags_qualquer']=[] if all_mode else tags
    elif cmd=='pclear': f['tags_todas']=[]; f['tags_qualquer']=[]
    elif cmd=='palert': p['alertas']=not p['alertas']
    elif cmd=='pupdates': p['atualizacoes']=not p['atualizacoes']
    elif cmd=='psall': p['fontes']=[]; preferences.salvar(chat,p); return source_picker(p)
    elif cmd=='ps' and len(parts)==2:
        s=next((s for s in db.fontes().values() if s['id']==int(parts[1]) and s['ativo']),None)
        if s:
            selected=set(p['fontes']); selected.symmetric_difference_update({s['nome']}); p['fontes']=sorted(selected); preferences.salvar(chat,p)
        return source_picker(p)
    elif cmd=='pst' and len(parts)==2 and parts[1] in STATUS:
        selected=set(f.get('situacoes',[])); selected.symmetric_difference_update({parts[1]}); f['situacoes']=sorted(selected); preferences.salvar(chat,p); return status_picker(p)
    elif cmd=='preset_confirm': return screen('Restaurar os filtros definidos no arquivo de configuração e reativar os alertas?',[[button('Sim, restaurar','preset'),button('Cancelar','prefs')]],'prefs')
    elif cmd=='preset': preferences.restaurar(chat); return pref_screen(preferences.carregar(chat,config))
    else: return home()
    preferences.salvar(chat,p)
    return pref_screen(p)


def command(text, chat, config):
    text=text.strip(); parts=text.split(); cmd=parts[0].split('@')[0].lower() if parts else ''
    aliases={'/start':'home','/menu':'home','/editais':'explore','/filtros':'prefs','/preferencias':'prefs','/tags':'ptags','/fontes':'sources','/status':'status','/ajuda':'help','/help':'help',
             '🔎 Explorar':'explore','⚙️ Preferências':'prefs','🏛 Fontes':'sources','📊 Status':'status'}
    if cmd=='/editais' and len(parts)>1:
        # Preserve the old typed command without changing notification preferences.
        p=preferences.carregar(chat,config); tags=parts[1:]
        if set(tags)-set(carregar_tags()): return screen('Tag desconhecida. Consulte as categorias.',[[button('🏷 Ver tags','btags')]],'explore')
        if len(tags)==1: return listing('t.'+tags[0],0,p)
        # Multi-tag search directs to preferences for persistent AND selection, no silent mutation.
        items=[i for i in db.listar_oportunidades() if i['fonte_ativa'] and set(tags).issubset(i['tags'])]
        rows=[[button(short(i['titulo'],45),f"d:{i['id']}:all:0")] for i in items[:PAGE_SIZE]]
        return screen(f'<b>{len(items)} oportunidades</b> com todas as tags informadas.\n'+ '\n\n'.join(item_block(i,True) for i in items[:PAGE_SIZE]),rows,'explore')
    action=aliases.get(text,aliases.get(cmd))
    return route(action,chat,config) if action else screen('Use o menu para consultar oportunidades ou configurar seus interesses.',[[button('🔎 Explorar','explore')]])
