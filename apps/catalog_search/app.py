"""Screen of the catalog search app (F15). Rules live in ``search_service``; this file only shows them.

Run locally: ``streamlit run app.py`` from this folder, with a ``.env`` (see ``.env.example``). The default mode is offline.
The text typed is sent through a click callback, so a rerun never sends something other than what was on screen. Queries live
in session state only: nothing is written to a store or a log (FR-019).
"""
from __future__ import annotations

import os
from pathlib import Path

import streamlit as st

import backends
import settings as app_settings
from search_service import (
    FALLBACK,
    FIELDS_NOTE,
    INDEX,
    MAX_QUERY_LENGTH,
    MESSAGES,
    OFFLINE,
    OK,
    UNAVAILABLE,
    WHY_SENTENCE,
    SearchOutcome,
    banner,
    search,
)

QUERY, OUTCOME = "query_text", "outcome"


@st.cache_resource
def configuration():
    environ = {**app_settings.load_env_file(Path(__file__).with_name(".env"))}
    prefixes = ("CATALOG", "SCHEMA", "DATABRICKS_", "WAREHOUSE_ID", "VS_")
    environ.update({k: v for k, v in os.environ.items() if k.startswith(prefixes)})
    return app_settings.load(environ)


def user_token(config) -> str:
    """The signed-in user's token: the one a Databricks App forwards, else the one of the named local profile."""
    forwarded = st.context.headers.get("X-Forwarded-Access-Token")
    if forwarded:
        return forwarded
    from databricks.sdk import WorkspaceClient

    header = WorkspaceClient(profile=config.profile).config.authenticate().get("Authorization", "")
    return header.removeprefix("Bearer ")


def build_backend(config):
    if config.mode == OFFLINE:
        return backends.LocalBackend()
    token = user_token(config)
    if config.mode == INDEX:
        index_name = f"{config.catalog}.{config.schema}.{config.vs_index}"
        return backends.IndexBackend(backends.index_from_environment(token, config.host, config.vs_endpoint, index_name))
    return backends.VectorBackend(backends.sql_connect_from_environment(token, config.host, config.warehouse_id),
                                  config.catalog, config.schema)


def run_search() -> None:
    """Click callback: it reads the box as it was on screen when the button was clicked."""
    config = configuration()
    query = st.session_state.get(QUERY, "")
    if not query.strip() or len(query.strip()) > MAX_QUERY_LENGTH:  # no backend call (and no token fetch) for these
        st.session_state[OUTCOME] = search(None, query, config.mode)
        return
    try:
        backend = build_backend(config)
    except Exception:
        st.session_state[OUTCOME] = SearchOutcome(UNAVAILABLE, config.mode, message=MESSAGES[UNAVAILABLE])
        return
    st.session_state[OUTCOME] = search(backend, query, config.mode)


def show_results(outcome) -> None:
    if outcome.status != OK:
        (st.info if outcome.status in ("empty", "too_long", "syncing") else st.error)(outcome.message)
        return
    label = banner(outcome.mode)
    if label:
        st.warning(f"Mode {outcome.mode}: {label}")
    if outcome.skipped:
        st.caption(f"{outcome.skipped} products skipped: they have no vector.")
    if not outcome.results:
        st.info("Nothing found.")
        return
    st.dataframe([{"Product": r.product_name, "Category": r.category, "Score": f"{r.score:.3f}"} for r in outcome.results],
                 hide_index=True, width="stretch")
    with st.expander("Why these results?"):
        for result in outcome.results:
            words = ", ".join(result.matched_fields) or "none"
            st.text(f"{result.product_name} ({result.score:.3f}): {result.search_text}\n"
                    f"  fields sharing words with the query: {words}")
        st.caption(WHY_SENTENCE)


def main() -> None:
    st.set_page_config(page_title="Ask the catalog", layout="wide")
    st.title("Ask the catalog")
    try:
        config = configuration()
    except app_settings.SettingsError as error:
        st.error(str(error))
        return
    labels = {INDEX: "managed Vector Search index", FALLBACK: "embedding table (fallback)", OFFLINE: "offline demo"}
    mode_label = labels[config.mode]
    st.caption(f"Path in use: {mode_label}")
    st.text_input("What are you looking for?", key=QUERY, max_chars=400)
    st.caption(FIELDS_NOTE)
    st.button("Search", on_click=run_search)
    if OUTCOME in st.session_state:
        show_results(st.session_state[OUTCOME])


main()
