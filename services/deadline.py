"""Extração conservadora de datas: nunca usa a data da coleta como ano."""
import re
from datetime import date, datetime
from zoneinfo import ZoneInfo
from services.classifier import normalizar

MESES = 'janeiro fevereiro marco abril maio junho julho agosto setembro outubro novembro dezembro'.split()
M = '|'.join(MESES)
D = rf'(?:\d{{1,2}}\s*/\s*\d{{1,2}}(?:\s*/\s*\d{{4}})?|\d{{1,2}}\s+de\s+(?:{M})(?:\s+de\s+\d{{4}})?)'
CONTEXTO = r'inscri(?:cao|coes)|submiss(?:ao|oes)|envio (?:de|das) propostas|recebimento de propostas|candidaturas?'
FIM = r'(?:ate|a|ao|e)\s+(?:(?:as?\s+)?\d{1,2}h(?:\d{2})?\s+)?(?:o\s+)?(?:dia\s+)?'


def hoje():
    return datetime.now(ZoneInfo('America/Fortaleza')).date()


def interpretar(valor, publicado=None):
    valor = normalizar(valor).strip()
    try:
        if '/' in valor:
            partes = [int(x.strip()) for x in valor.split('/')]
            d, m = partes[:2]; ano = partes[2] if len(partes) == 3 else None
        else:
            partes = valor.split(' de ')
            d, m = int(partes[0]), MESES.index(partes[1])+1
            ano = int(partes[2]) if len(partes) == 3 else None
        if ano is None:
            if not publicado: return None
            opcoes = [date(a,m,d) for a in (publicado.year-1, publicado.year, publicado.year+1) if not (m == 2 and d == 29 and a % 4)]
            escolhido = min(opcoes, key=lambda x: abs((x-publicado).days))
            if abs((escolhido-publicado).days) > 120: return None
            return escolhido
        return date(ano,m,d)
    except (ValueError, IndexError):
        return None


def data_publicacao(valor):
    if not valor: return None
    m = re.search(r'\b(20\d{2}-\d{2}-\d{2})(?=T|\b)', valor)
    if m:
        try: return date.fromisoformat(m[1])
        except ValueError: pass
    texto = normalizar(valor)
    m = re.search(rf'\b(\d{{1,2}})\s+(?:de\s+)?({M})\s+(?:de\s+)?(20\d{{2}})\b', texto)
    if m: return interpretar(f'{m[1]} de {m[2]} de {m[3]}')
    m = re.search(r'\b\d{1,2}/\d{1,2}/20\d{2}\b', texto)
    return interpretar(m[0]) if m else None


def extrair(titulo, rotulo='', corpo='', publicado=None):
    candidatos = []
    for origem, texto in [('titulo', titulo), ('rotulo', rotulo), ('conteudo', corpo)]:
        for linha in re.split(r'\n|(?<=[.!?;])\s+', normalizar(texto)):
            for contexto in re.finditer(CONTEXTO, linha):
                trecho = linha[contexto.start():contexto.start()+190]
                if re.search(r'\b(?:resultado|recurso|homologacao)\b', trecho.split('ate')[0]): continue
                # Intervalo completo ou abreviado: de 23 a 29 de outubro.
                intervalo = re.search(rf'\b(?:de|entre)\s+(?:dia\s+)?(?P<inicio>{D}|\d{{1,2}})\s+{FIM}(?P<fim>{D})\b', trecho) or re.search(rf'\b(?P<inicio>{D})\s+{FIM}(?P<fim>{D})\b', trecho)
                fim = intervalo or re.search(rf'\bate\s+(?:(?:as?\s+)?\d{{1,2}}h(?:\d{{2}})?\s+)?(?:o\s+)?(?:dia\s+)?(?P<fim>{D})\b', trecho)
                if not fim: continue
                final = interpretar(fim['fim'], publicado)
                if not final: continue
                inicio = None
                if intervalo:
                    bruto = intervalo['inicio']
                    if bruto.isdigit():
                        try: inicio = final.replace(day=int(bruto))
                        except ValueError: pass
                    else: inicio = interpretar(bruto, publicado or final)
                    if inicio and inicio > final: inicio = None
                candidatos.append((final, inicio, origem, trecho[:190]))
    if not candidatos or len({x[0] for x in candidatos}) > 1:
        return {'inscricoes_de': None, 'inscricoes_ate': None, 'prazo_origem': None, 'prazo_evidencia': 'Datas conflitantes; confira a fonte.' if candidatos else None}
    final, inicio, origem, evidencia = next((x for x in candidatos if x[1]), candidatos[0])
    return {'inscricoes_de': inicio.isoformat() if inicio else None, 'inscricoes_ate': final.isoformat(), 'prazo_origem': origem, 'prazo_evidencia': evidencia}


def situacao(item, referencia=None):
    ref = (referencia or hoje()).isoformat()
    if item.get('situacao_fonte') == 'encerrado': return 'encerrado'
    if item.get('inscricoes_ate') and item['inscricoes_ate'] < ref: return 'encerrado'
    if item.get('inscricoes_de') and item['inscricoes_de'] > ref: return 'futuro'
    if item.get('inscricoes_ate') and item.get('inscricoes_de'): return 'aberto'
    # Prazo final conhecido, mas sem início: não afirmar abertura.
    return 'indeterminado'
