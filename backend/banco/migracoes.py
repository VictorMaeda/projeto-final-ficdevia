"""Migrações pequenas e transacionais das tabelas do portal."""

from sqlalchemy import Engine, inspect, text


TABELAS_RENOMEADAS = {
    "web_estado": "controle_protocolos",
    "web_solicitacoes": "dados_solicitacoes",
    "web_anexos": "dados_anexos",
    "web_historico": "dados_historico",
    "web_revisoes": "dados_revisoes",
    "web_auditoria": "registros_auditoria",
    "web_relatorios": "relatorios",
}


def migrar_nomes_tabelas(engine: Engine) -> None:
    """Renomeia sem recriar linhas e sem sobrescrever tabelas de mesmo nome."""
    with engine.begin() as connection:
        if engine.dialect.name == "sqlite":
            connection.exec_driver_sql("BEGIN IMMEDIATE")
        elif engine.dialect.name == "postgresql":
            connection.execute(text("SET LOCAL lock_timeout = '10s'"))
            connection.execute(text("SELECT pg_advisory_xact_lock(73642018)"))
        names = set(inspect(connection).get_table_names())
        conflicts = [new for old, new in TABELAS_RENOMEADAS.items() if old in names and new in names]
        if conflicts:
            raise ValueError("Renomeação cancelada: nomes de tabelas já utilizados: " + ", ".join(conflicts))
        quote = connection.dialect.identifier_preparer.quote
        for old, new in TABELAS_RENOMEADAS.items():
            if old in names:
                connection.execute(text(f"ALTER TABLE {quote(old)} RENAME TO {quote(new)}"))


def unificar_perfis_servidor(engine: Engine) -> None:
    """Mantém IDs e vínculos de pessoas ao unificar os perfis humanos antigos."""
    with engine.begin() as connection:
        connection.execute(text(
            "UPDATE solicitantes SET perfil = 'servidor' "
            "WHERE perfil IN ('revisor', 'gestor')"
        ))
