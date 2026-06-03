"""Funções utilitárias para análise dos microdados ENADE.

Fornece carregamento de arquivos processados, detecção de colunas relevantes
e cálculos simples para os insights pedidos.
"""
from __future__ import annotations

import json
import os
from typing import Optional

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

REGION_MAP = {
    1: "Norte",
    2: "Nordeste",
    3: "Sudeste",
    4: "Sul",
    5: "Centro-Oeste",
}

UF_MAP = {
    11: "Rondônia",
    12: "Acre",
    13: "Amazonas",
    14: "Roraima",
    15: "Pará",
    16: "Amapá",
    17: "Tocantins",
    21: "Maranhão",
    22: "Piauí",
    23: "Ceará",
    24: "Rio Grande do Norte",
    25: "Paraíba",
    26: "Pernambuco",
    27: "Alagoas",
    28: "Sergipe",
    29: "Bahia",
    31: "Minas Gerais",
    32: "Espírito Santo",
    33: "Rio de Janeiro",
    35: "São Paulo",
    41: "Paraná",
    42: "Santa Catarina",
    43: "Rio Grande do Sul",
    50: "Mato Grosso do Sul",
    51: "Mato Grosso",
    52: "Goiás",
    53: "Distrito Federal",
}

ADMIN_MAP = {
    1: "Pública Federal",
    2: "Pública Estadual",
    3: "Pública Municipal",
    4: "Privada com fins lucrativos",
    5: "Privada sem fins lucrativos",
    6: "Privada - Particular em sentido estrito",
    7: "Especial",
    8: "Privada comunitária",
    9: "Privada confessional"
}

MODALITY_MAP = {
    1: "Presencial",
    2: "Educação a Distância",
}

SEX_MAP = {
    1: "Masculino",
    2: "Feminino",
    9: "Ignorado",
}

# Cache para o mapeamento de cursos para áreas (carregado sob demanda)
_COURSE_AREA_CACHE: dict[str, dict] | None = None

COLUMN_LABELS = {
    "year": "Ano",
    "score": "Nota",
    "area": "Área",
    "region": "Região",
    "admin": "Categoria Administrativa",
    "income": "Renda",
    "sex": "Sexo",
    "age": "Idade",
    "course": "Curso",
    "institution": "Instituição",
    "uf": "UF",
}


def list_processed(path: str = "data/processed") -> list[str]:
    if not os.path.exists(path):
        return []
    files = [
        os.path.join(path, f)
        for f in os.listdir(path)
        if f.lower().endswith(('.csv', '.parquet')) and not f.lower().endswith('_meta.json')
    ]
    return sorted(files)


def load_table(path: str) -> pd.DataFrame:
    if path.lower().endswith('.csv'):
        return pd.read_csv(path)
    return pd.read_parquet(path)


def _find_column(df: pd.DataFrame, candidates: list[str]) -> Optional[str]:
    cols = [c.lower() for c in df.columns]
    for cand in candidates:
        for i, c in enumerate(cols):
            if cand in c:
                return df.columns[i]
    return None


def detect_score_column(df: pd.DataFrame) -> Optional[str]:
    return _find_column(df, ["nota", "nt_", "nt", "score", "media", "resultado"]) or (
        df.select_dtypes(include=["number"]).columns[0] if df.select_dtypes(include=["number"]).shape[1] > 0 else None
    )


def translate_series(series: pd.Series, column_name: str) -> pd.Series:
    clean_name = column_name.lower()
    mapping = None
    if "regiao" in clean_name:
        mapping = REGION_MAP
    elif "uf" in clean_name and clean_name != "uf":
        mapping = UF_MAP
    elif "uf" == clean_name or clean_name == "uf":
        mapping = UF_MAP
    elif "categ" in clean_name or "admin" in clean_name or "categoria" in clean_name:
        mapping = ADMIN_MAP
    elif "modalidade" in clean_name or "modal" in clean_name:
        mapping = MODALITY_MAP
    elif "sexo" in clean_name:
        mapping = SEX_MAP
    if mapping is None:
        return series
    return series.map(mapping).fillna(series.astype(str))


def translate_column_name(name: str) -> str:
    return COLUMN_LABELS.get(name, name)


def detect_area_column(df: pd.DataFrame) -> Optional[str]:
    return _find_column(df, ["area", "grande_area", "grande_area_conhecimento", "cod_area"])


def detect_region_column(df: pd.DataFrame) -> Optional[str]:
    return _find_column(df, ["regiao", "co_regiao", "uf", "sg_uf", "estado"])


def detect_admin_column(df: pd.DataFrame) -> Optional[str]:
    return _find_column(df, ["categoria", "admin", "tp_categoria", "tipo"])


def load_course_area_mapping(mapping_file: str = "data/processed/curso_area_mapping_census.json") -> dict[str, dict]:
    """Carrega mapeamento de cursos para áreas do JSON do Censo."""
    global _COURSE_AREA_CACHE
    
    if _COURSE_AREA_CACHE is not None:
        return _COURSE_AREA_CACHE
    
    if not os.path.exists(mapping_file):
        return {}
    
    try:
        with open(mapping_file, "r", encoding="utf-8") as f:
            data = json.load(f)
        _COURSE_AREA_CACHE = data.get("course_to_area", {})
        return _COURSE_AREA_CACHE
    except Exception as e:
        print(f"Aviso: não foi possível carregar {mapping_file}: {e}")
        return {}


def translate_course_to_area(course_code: str) -> Optional[str]:
    """Traduz código de curso para nome da área usando mapeamento do Censo."""
    mapping = load_course_area_mapping()
    if not mapping:
        return None
    
    course_str = str(course_code).strip() if course_code else ""
    info = mapping.get(course_str)
    if info:
        return info.get("cine_name")
    return None


def top_area_by_score(df: pd.DataFrame, score_col: str, area_col: str, top_n: int = 10):
    agg = df.groupby(area_col)[score_col].mean().sort_values(ascending=False).head(top_n)
    fig, ax = plt.subplots(figsize=(8, max(3, 0.4 * len(agg))))
    agg.plot(kind="barh", ax=ax)
    ax.invert_yaxis()
    ax.set_xlabel("Média de nota")
    ax.set_title("Melhores áreas por média de nota")
    plt.tight_layout()
    return fig, agg.reset_index().rename(columns={score_col: "mean_score"})


def performance_by_region(df: pd.DataFrame, score_col: str, region_col: str):
    agg = df.groupby(region_col)[score_col].mean().sort_values(ascending=False)
    fig, ax = plt.subplots(figsize=(8, max(3, 0.4 * len(agg))))
    agg.plot(kind="bar", ax=ax)
    ax.set_ylabel("Média de nota")
    ax.set_title("Desempenho por região")
    plt.tight_layout()
    return fig, agg.reset_index().rename(columns={score_col: "mean_score"})


def socioeconomic_profile(df: pd.DataFrame, candidates: list[str] | None = None):
    # Retorna contagens para algumas colunas sócio-econômicas encontradas
    if candidates is None:
        candidates = ["renda", "renda_familiar", "escolaridade", "grau_instrucao", "cor", "raca", "sexo"]
    found = {}
    for cand in candidates:
        col = _find_column(df, [cand])
        if col:
            found[col] = df[col].value_counts(dropna=False).head(20)
    return found


def compare_public_private(df: pd.DataFrame, score_col: str, admin_col: str):
    agg = df.groupby(admin_col)[score_col].agg(["mean", "count"]).sort_values("mean", ascending=False)
    fig, ax = plt.subplots(figsize=(8, max(3, 0.4 * len(agg))))
    agg["mean"].plot(kind="bar", ax=ax)
    ax.set_ylabel("Média de nota")
    ax.set_title("Comparação por categoria administrativa")
    plt.tight_layout()
    return fig, agg.reset_index().rename(columns={"mean": "mean_score", "count": "n"})


def performance_by_course_area(df: pd.DataFrame, score_col: str, course_col: str, top_n: int = 15):
    """Agrupa cursos por área usando mapeamento do Censo e calcula desempenho."""
    df_copy = df[[course_col, score_col]].copy()
    
    # Mapeia cada curso para sua área
    df_copy["area_name"] = df_copy[course_col].apply(lambda x: translate_course_to_area(x) or "Desconhecido")
    
    # Agrupa por área e calcula média
    agg = df_copy.groupby("area_name")[score_col].agg(["mean", "count"]).sort_values("mean", ascending=False).head(top_n)
    
    fig, ax = plt.subplots(figsize=(10, max(4, 0.5 * len(agg))))
    agg["mean"].plot(kind="barh", ax=ax, color="steelblue")
    ax.invert_yaxis()
    ax.set_xlabel("Média de nota")
    ax.set_title(f"Desempenho por área (top {top_n})")
    ax.grid(axis="x", alpha=0.3)
    plt.tight_layout()
    
    return fig, agg.reset_index().rename(columns={"mean": "mean_score", "count": "n_alunos"})


def dw_summary(df: pd.DataFrame) -> pd.DataFrame:
    missing = df.isna().sum()
    unique = df.nunique(dropna=False)
    summary = pd.DataFrame({
        "dtype": df.dtypes.astype(str),
        "missing": missing,
        "% missing": (missing / len(df) * 100).round(2),
        "unique": unique,
    })
    return summary.sort_values("% missing", ascending=False)
