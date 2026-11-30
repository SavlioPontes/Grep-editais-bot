"""Inicializa o banco SQLite do bot de monitoramento de oportunidades."""
from pathlib import Path
import sqlite3
import json
import os
from contextlib import closing

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = Path(os.environ.get("GREP_DB_PATH", ROOT / "data" / "editais.db"))

FONTES = [
    ("UFC - Portal de Editais", "UFC", "Portal", "https://ufcinforma.ufc.br/pt/marcador/editais"),
    ("UFC - PREX", "UFC", "PREX", "https://prex.ufc.br/pt/novos-editais/editais/"),
    ("UFC - PROGRAD", "UFC", "PROGRAD", "https://prograd.ufc.br/pt/category/editais-e-resultados/"),
    ("UFC - PRPPG", "UFC", "PRPPG", "https://prppg.ufc.br/pt/editais/"),
    ("UFC - PRAE", "UFC", "PRAE", "https://prae.ufc.br/pt/category/editais-e-resultados/"),
    ("UFC - CCV", "UFC", "CCV", "https://ccv.ufc.br/concursos/em-andamento/"),
    ("CNPq - Chamadas Públicas", "CNPq", None, "https://www.gov.br/cnpq/pt-br/chamadas/Busca_abertas"),
    ("FUNCAP - Editais e Chamadas", "FUNCAP", None, "https://montenegro.funcap.ce.gov.br/sugba/editais-site-wordpress/"),
]

def carregar_tags():
    with (ROOT / "config" / "tags.json").open(encoding="utf-8") as arquivo:
        return json.load(arquivo)


SCHEMA = """
CREATE TABLE IF NOT EXISTS fontes (
    id INTEGER PRIMARY KEY,
    nome TEXT NOT NULL UNIQUE,
    instituicao TEXT NOT NULL,
    setor TEXT,
    url TEXT NOT NULL,
    ativo INTEGER NOT NULL DEFAULT 0 CHECK (ativo IN (0, 1)),
    ultima_coleta TEXT
);

CREATE TABLE IF NOT EXISTS oportunidades (
    id INTEGER PRIMARY KEY,
    fonte_id INTEGER NOT NULL REFERENCES fontes(id),
    titulo TEXT NOT NULL,
    url TEXT NOT NULL UNIQUE,
    rotulo_original TEXT,
    resumo TEXT,
    publicado_em TEXT,
    inscricoes_ate TEXT,
    hash_conteudo TEXT,
    versao INTEGER NOT NULL DEFAULT 1,
    primeira_coleta TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    ultima_coleta TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS tags (
    id INTEGER PRIMARY KEY,
    nome TEXT NOT NULL UNIQUE,
    grupo TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS oportunidade_tags (
    oportunidade_id INTEGER NOT NULL REFERENCES oportunidades(id) ON DELETE CASCADE,
    tag_id INTEGER NOT NULL REFERENCES tags(id) ON DELETE CASCADE,
    PRIMARY KEY (oportunidade_id, tag_id)
);

CREATE TABLE IF NOT EXISTS notificacoes (
    id INTEGER PRIMARY KEY,
    oportunidade_id INTEGER NOT NULL REFERENCES oportunidades(id) ON DELETE CASCADE,
    chat_id TEXT NOT NULL,
    versao INTEGER NOT NULL,
    enviada_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (oportunidade_id, chat_id, versao)
);

CREATE TABLE IF NOT EXISTS preferencias_chat (
    chat_id TEXT PRIMARY KEY,
    dados TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_oportunidades_fonte ON oportunidades(fonte_id);
CREATE INDEX IF NOT EXISTS idx_oportunidades_prazo ON oportunidades(inscricoes_ate);
CREATE INDEX IF NOT EXISTS idx_tags_grupo ON tags(grupo);
"""


def inicializar_banco() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(DB_PATH)) as conexao, conexao:
        conexao.execute("PRAGMA foreign_keys = ON")
        conexao.executescript(SCHEMA)
        colunas = {r[1] for r in conexao.execute("PRAGMA table_info(oportunidades)")}
        for nome, tipo in {"inscricoes_de": "TEXT", "prazo_evidencia": "TEXT", "prazo_origem": "TEXT", "situacao_fonte": "TEXT", "detalhes_ok": "INTEGER NOT NULL DEFAULT 0", "detalhes_em": "TEXT", "link_publico": "TEXT"}.items():
            if nome not in colunas:
                conexao.execute(f"ALTER TABLE oportunidades ADD COLUMN {nome} {tipo}")
        conexao.execute("CREATE TABLE IF NOT EXISTS coletas_iniciais (fonte_id INTEGER PRIMARY KEY REFERENCES fontes(id))")
        conexao.execute("CREATE TABLE IF NOT EXISTS eventos (oportunidade_id INTEGER NOT NULL REFERENCES oportunidades(id) ON DELETE CASCADE, versao INTEGER NOT NULL, tipo TEXT NOT NULL, criado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(oportunidade_id,versao))")
        conexao.executemany(
            "INSERT OR IGNORE INTO fontes (nome, instituicao, setor, url) VALUES (?, ?, ?, ?)",
            FONTES,
        )
        for nome, _, _, url in FONTES:
            conexao.execute("UPDATE fontes SET url=? WHERE nome=?", (url,nome))
        conexao.executemany(
            "INSERT INTO tags (nome, grupo) VALUES (?, ?) "
            "ON CONFLICT(nome) DO UPDATE SET grupo = excluded.grupo",
            [(nome, regra["grupo"]) for nome, regra in carregar_tags().items()],
        )
        # Remove a categoria genérica substituída por concurso-publico.
        conexao.execute("DELETE FROM tags WHERE nome = ?", ("concurso",))
        total_fontes = conexao.execute("SELECT COUNT(*) FROM fontes").fetchone()[0]
        total_tags = conexao.execute("SELECT COUNT(*) FROM tags").fetchone()[0]
    print(f"Banco inicializado em: {DB_PATH}")
    print(f"Fontes cadastradas: {total_fontes} | Tags cadastradas: {total_tags}")


if __name__ == "__main__":
    inicializar_banco()
