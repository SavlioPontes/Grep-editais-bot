import re
import unicodedata
from database.init_db import carregar_tags


def normalizar(texto):
    return ''.join(c for c in unicodedata.normalize('NFKD', texto or '') if not unicodedata.combining(c)).lower()


def classificar(titulo, rotulo='', resumo='', extras=()):
    regras = carregar_tags()
    principal = normalizar(f'{titulo} {rotulo}')
    corpo = normalizar(resumo[:5000])
    tags = set(extras)
    for tag, regra in regras.items():
        # O corpo complementa área/público; tipo vem do título/rótulo.
        texto = principal if regra['grupo'] == 'tipo' else principal + ' ' + corpo
        if any(re.search(r'\b' + re.escape(normalizar(p)) + r'\b', texto) for p in regra['palavras']):
            tags.add(tag)
    return sorted(tags.intersection(regras))


def resultado(titulo):
    return bool(re.match(r'\s*(?:resultado|homologacao|lista de aprovados|classificacao|convocacao|gabarito)\b', normalizar(titulo))) or bool(re.search(r'\b(?:publica|divulga)\s+(?:o\s+)?resultado\b', normalizar(titulo)))
