from services.classifier import resultado, normalizar


def corresponde(item, filtros):
    tags=set(item['tags'])
    inst={normalizar(x) for x in filtros.get('instituicoes',[])}
    if inst and normalizar(item['instituicao']) not in inst: return False
    qualquer=set(filtros.get('tags_qualquer',[]))
    if qualquer and not tags.intersection(qualquer): return False
    if not set(filtros.get('tags_todas',[])).issubset(tags): return False
    if tags.intersection(filtros.get('tags_excluir',[])): return False
    situacoes=filtros.get('situacoes',[])
    if situacoes and item['situacao'] not in situacoes: return False
    if filtros.get('ignorar_resultados') and resultado(item['titulo']): return False
    return True
