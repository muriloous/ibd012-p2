"""Streamlit app para explorar o DW ENADE e mostrar insights.

Abas:
- DW: lista de arquivos processados e visualização rápida
- Insights: gráficos automáticos para as perguntas solicitadas
"""
from __future__ import annotations

import streamlit as st

from scripts.analysis_enade import (
    list_processed,
    load_table,
    detect_score_column,
    detect_area_column,
    detect_region_column,
    detect_admin_column,
    top_area_by_score,
    performance_by_region,
    performance_by_course_area,
    socioeconomic_profile,
    compare_public_private,
    dw_summary,
    translate_series,
    translate_column_name,
)


st.set_page_config(page_title="ENADE DW Explorer", layout="wide")


def show_dw_tab():
    st.header("Visão do DW processado")
    files = list_processed()
    if not files:
        st.info("Nenhum arquivo processado encontrado em data/processed. Rode o ETL primeiro.")
        return

    sel = st.selectbox("Arquivo processado", files)
    if sel:
        df = load_table(sel)
        st.subheader("Visão geral do DW")
        st.metric("Linhas", len(df))
        st.metric("Colunas", len(df.columns))
        st.markdown("**Níveis de granularidade:**")
        st.write([translate_column_name(c) for c in df.columns.tolist()])

        st.subheader("Resumo descritivo das colunas")
        summary = dw_summary(df)
        summary.index = [translate_column_name(i) for i in summary.index]
        summary = summary.rename(columns={"dtype": "Tipo", "missing": "Faltantes", "% missing": "% Faltantes", "unique": "Únicos"})
        st.dataframe(summary)

        st.subheader("Distribuições principais")
        cols_to_plot = [c for c in ["year", "score", "area", "region", "admin", "sex", "age", "course", "institution", "uf"] if c in df.columns]
        for col in cols_to_plot:
            if df[col].nunique(dropna=False) <= 40:
                st.write(f"**{translate_column_name(col)}**")
                series = translate_series(df[col], col)
                st.bar_chart(series.value_counts(dropna=False).head(20))


def show_insights_tab():
    st.header("Insights automáticos")
    files = list_processed()
    if not files:
        st.info("Nenhum arquivo processado encontrado em data/processed. Rode o ETL primeiro.")
        return

    sel = st.selectbox("Escolha a tabela para análise", files, key="ins_sel")
    if not sel:
        return
    df = load_table(sel)

    score_col = detect_score_column(df)
    area_col = detect_area_column(df)
    region_col = detect_region_column(df)
    admin_col = detect_admin_column(df)

    st.markdown("**Colunas detectadas automaticamente**")
    st.write({
        "Nota": score_col,
        "Área": area_col,
        "Região": region_col,
        "Categoria Administrativa": admin_col,
    })

    df_plot = df.copy()
    if area_col:
        df_plot[area_col] = translate_series(df_plot[area_col], area_col)
    if region_col:
        df_plot[region_col] = translate_series(df_plot[region_col], region_col)
    if admin_col:
        df_plot[admin_col] = translate_series(df_plot[admin_col], admin_col)
    if "sex" in df_plot.columns:
        df_plot["sex"] = translate_series(df_plot["sex"], "sex")
    if "uf" in df_plot.columns:
        df_plot["uf"] = translate_series(df_plot["uf"], "uf")

    if score_col and area_col:
        st.subheader("Qual área tem melhores notas?")
        fig, _ = top_area_by_score(df_plot, score_col, area_col, top_n=15)
        st.pyplot(fig)
    else:
        st.warning("Não foi possível detectar colunas de área/nota para esta tabela.")

    if score_col and region_col:
        st.subheader("Desempenho por região")
        fig, _ = performance_by_region(df_plot, score_col, region_col)
        st.pyplot(fig)
    else:
        st.warning("Não foi possível detectar coluna de região/nota para esta tabela.")

    if score_col and "course" in df.columns:
        st.subheader("Desempenho por área de conhecimento (mapeado a partir dos cursos)")
        fig, area_stats = performance_by_course_area(df, score_col, "course", top_n=15)
        st.pyplot(fig)
        st.dataframe(area_stats, use_container_width=True)
    else:
        st.info("Coluna 'course' não encontrada para análise por área.")

    st.subheader("Perfil socioeconômico dos alunos")
    socio = socioeconomic_profile(df)
    if socio:
        for col, counts in socio.items():
            st.write(f"**{translate_column_name(col)}**")
            series = translate_series(counts.index.to_series(), col)
            translated_counts = counts.copy()
            translated_counts.index = series
            st.bar_chart(translated_counts)
    else:
        st.info("Nenhuma coluna sócio-econômica conhecida encontrada automaticamente.")

    if score_col and admin_col:
        st.subheader("Comparação entre categorias administrativas (ex.: pública x privada)")
        fig, _ = compare_public_private(df_plot, score_col, admin_col)
        st.pyplot(fig)
    else:
        st.warning("Não foi possível detectar coluna administrativa/nota para esta tabela.")


def main():
    st.title("ENADE — DW Explorer & Insights")
    tab1, tab2 = st.tabs(["DW", "Insights"])
    with tab1:
        show_dw_tab()
    with tab2:
        show_insights_tab()


if __name__ == "__main__":
    main()
