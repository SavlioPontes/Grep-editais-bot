import argparse
import json
import logging
import os
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path
from dotenv import load_dotenv
from database.init_db import inicializar_banco, ROOT
from database import repository as db
from scrapers.common import Web, extrair_detalhes
from scrapers.sources import NOMES, EXTRAS, coletar
from services.filters import corresponde
from services.telegram import notificar, enviar, rodar_comandos

log=logging.getLogger('grep')


def config():
    with (ROOT/'config'/'settings.json').open(encoding='utf-8') as f:
        c=json.load(f)
    if set(c['fontes_ativas'])-set(NOMES): raise ValueError('Fonte desconhecida em settings.json')
    for k in ('intervalo_minutos','limite_por_fonte','intervalo_detalhes_horas','max_notificacoes_por_ciclo'):
        if not isinstance(c[k],int) or c[k]<1: raise ValueError(f'{k} deve ser inteiro positivo')
    from database.init_db import carregar_tags
    for k in ('tags_qualquer','tags_todas','tags_excluir'):
        if set(c['filtros'].get(k,[]))-set(carregar_tags()): raise ValueError(f'Tag desconhecida em {k}')
    return c


def precisa_detalhes(antigo,item,c):
    if not antigo or not antigo.get('detalhes_ok') or antigo['titulo']!=item['titulo'] or not antigo.get('detalhes_em'): return True
    try:
        ultima=datetime.fromisoformat(antigo['detalhes_em']).replace(tzinfo=timezone.utc)
        return datetime.now(timezone.utc)-ultima>=timedelta(hours=c['intervalo_detalhes_horas'])
    except ValueError: return True


def ciclo(c, somente=None, sem_telegram=False):
    inicializar_banco()
    db.ativar_fontes([NOMES[k] for k in c['fontes_ativas']])
    fontes=db.fontes()
    erros=0
    with Web(c) as web:
        for chave in (somente or c['fontes_ativas']):
            fonte=fontes[NOMES[chave]]
            try:
                itens=coletar(web,chave,fonte['url'],c['limite_por_fonte'])
                for item in itens:
                    antigo=db.buscar(item['url'])
                    if item.get('sem_detalhes'): continue
                    if antigo and antigo['fonte_id']!=fonte['id']: continue
                    if precisa_detalhes(antigo,item,c):
                        try: item.update(extrair_detalhes(web,item['url']))
                        except Exception as e: log.warning('Detalhes indisponíveis: %s (%s)',item['url'],type(e).__name__)
                r=db.salvar_coleta(fonte,itens,EXTRAS.get(chave,()))
                log.info('%s: %d coletados | %d novos | %d atualizados | %d histórico',chave,len(itens),r['novos'],r['atualizados'],r['historico'])
            except Exception as e:
                erros+=1
                log.error('%s: %s',chave,e)
    if not sem_telegram: log.info('Notificações enviadas: %d',notificar(c))
    return erros


def main():
    load_dotenv(ROOT/'.env')
    logging.basicConfig(level=logging.INFO,format='%(asctime)s %(levelname)s %(message)s')
    # httpx INFO pode imprimir URLs contendo tokens.
    logging.getLogger('httpx').setLevel(logging.WARNING)
    p=argparse.ArgumentParser(description='Grep Editais — monitoramento de oportunidades')
    p.add_argument('--bot',action='store_true',help='Executa os comandos do Telegram (em terminal separado)')
    p.add_argument('--watch',action='store_true',help='Executa coleta continuamente')
    p.add_argument('--fonte',choices=NOMES,action='append',help='Coleta apenas a fonte indicada (repetível)')
    p.add_argument('--sem-telegram',action='store_true')
    p.add_argument('--listar',action='store_true',help='Consulta o SQLite sem internet')
    p.add_argument('--tag',action='append',default=[],help='Filtra a listagem (todas as tags indicadas)')
    p.add_argument('--situacao',choices=['aberto','encerrado','futuro','indeterminado'])
    p.add_argument('--instituicao')
    p.add_argument('--meus-filtros',action='store_true',help='Aplica filtros de settings.json à listagem')
    p.add_argument('--testar-telegram',action='store_true',help='Envia mensagem de teste')
    p.add_argument('--limite',type=int,default=50,help='Limite da listagem')
    a=p.parse_args()
    c=config()
    if a.bot:
        inicializar_banco()
        db.ativar_fontes([NOMES[k] for k in c['fontes_ativas']])
        try: rodar_comandos(config)
        except KeyboardInterrupt: return 0
        except RuntimeError as e: p.error(str(e))
    if a.testar_telegram:
        token=os.getenv('TELEGRAM_BOT_TOKEN'); chat=os.getenv('TELEGRAM_CHAT_ID')
        if not token or not chat: p.error('Configure TELEGRAM_BOT_TOKEN e TELEGRAM_CHAT_ID em .env')
        enviar(token,chat,'Grep Editais: conexão configurada.'); print('Mensagem enviada.'); return 0
    if a.listar:
        inicializar_banco()
        itens=db.listar_oportunidades()
        filtros={'tags_todas':a.tag,'instituicoes':[a.instituicao] if a.instituicao else [],'situacoes':[a.situacao] if a.situacao else []}
        itens=[i for i in itens if corresponde(i,filtros) and (not a.meus_filtros or corresponde(i,c['filtros']))]
        for i in itens[:max(0,a.limite)]:
            print(f"[{i['situacao'].upper()}] {i['titulo']}\n  {i['fonte']} | {', '.join(i['tags'])}\n  Prazo: {i['inscricoes_ate'] or '?'} | {i['link_publico'] or i['url']}\n")
        print(f'{len(itens)} oportunidades encontradas.'); return 0
    if not a.watch: return int(bool(ciclo(c,a.fonte,a.sem_telegram)))
    try:
        while True:
            try:
                c=config() # permite mudar filtros sem reiniciar
                ciclo(c,a.fonte,a.sem_telegram)
            except Exception: log.exception('Ciclo interrompido; próxima tentativa programada.')
            time.sleep(c['intervalo_minutos']*60)
    except KeyboardInterrupt: log.info('Monitor encerrado.'); return 0


if __name__=='__main__':
    raise SystemExit(main())
