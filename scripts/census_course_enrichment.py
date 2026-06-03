#!/usr/bin/env python3
"""Baixa o Censo da Educação Superior 2024 e enriquece o mapeamento de cursos.

O script:
1. Baixa o Censo da Educação Superior 2024 do INEP
2. Extrai MICRODADOS_CADASTRO_CURSOS_2024.CSV
3. Mapeia CO_CURSO -> CO_CINE_AREA_GERAL usando a tabela do Censo
4. Salva um JSON com o mapeamento completo
5. Pode atualizar o AREA_MAP em analysis_enade.py

Uso:
    python scripts/census_course_enrichment.py \
        --censo-url https://download.inep.gov.br/microdados/microdados_censo_da_educacao_superior_2024.zip \
        --output data/processed/curso_area_mapping_census.json
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import tempfile
import zipfile
from pathlib import Path
from typing import Any

import pandas as pd
import requests
from tqdm import tqdm

CENSO_URL_DEFAULT = (
    "https://download.inep.gov.br/microdados/microdados_censo_da_educacao_superior_2024.zip"
)

CINE_AREA_MAP = {
    "01": "Educação",
    "02": "Artes",
    "03": "Humanidades",
    "04": "Ciências Sociais, Jornalismo e Informação",
    "05": "Comércio e Administração",
    "06": "Ciências Naturais, Matemática e Estatística",
    "07": "Tecnologia da Informação e Comunicação",
    "08": "Engenharia, Produção e Construção",
    "09": "Agricultura, Silvicultura, Pesca e Veterinária",
    "10": "Saúde e Bem-estar Social",
    "11": "Serviços",
}


def download_file(url: str, dest_path: str, verify: bool = True) -> str:
    """Baixa arquivo com barra de progresso."""
    os.makedirs(os.path.dirname(dest_path), exist_ok=True)
    
    with requests.get(url, stream=True, timeout=60, verify=verify) as r:
        r.raise_for_status()
        total_size = int(r.headers.get("content-length", 0))
        
        with open(dest_path, "wb") as f, tqdm(
            total=total_size,
            unit="B",
            unit_scale=True,
            desc=f"Baixando {os.path.basename(dest_path)}",
        ) as progress_bar:
            for chunk in r.iter_content(chunk_size=8192):
                if chunk:
                    f.write(chunk)
                    progress_bar.update(len(chunk))
    
    return dest_path


def extract_censo_cursos(zip_path: str, verbose: bool = False) -> pd.DataFrame:
    """Extrai MICRODADOS_CADASTRO_CURSOS_2024.CSV do zip."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        with zipfile.ZipFile(zip_path, "r") as z:
            z.extractall(tmp_dir)
        
        # Lista todos os arquivos para debug
        all_files = []
        for root, dirs, files in os.walk(tmp_dir):
            for file in files:
                all_files.append(file)
        
        if verbose:
            print(f"Arquivos encontrados no ZIP: {len(all_files)}")
            for f in all_files[:20]:
                print(f"  - {f}")
            if len(all_files) > 20:
                print(f"  ... e mais {len(all_files) - 20}")
        
        # Procura pelo arquivo de cadastro de cursos
        candidates = []
        for root, dirs, files in os.walk(tmp_dir):
            for file in files:
                file_lower = file.lower()
                if "cadastro_cursos" in file_lower and file_lower.endswith(".csv"):
                    candidates.append((root, file))
        
        if not candidates:
            raise FileNotFoundError(
                f"Não foi possível encontrar MICRODADOS_CADASTRO_CURSOS_2024.CSV no zip. "
                f"Total de arquivos: {len(all_files)}"
            )
        
        # Tenta ler o primeiro candidato encontrado
        for root, file in candidates:
            csv_path = os.path.join(root, file)
            print(f"Encontrado: {file}")
            
            # Tenta diferentes separadores e encodings
            separators = [",", ";", "|", "\t"]
            encodings = ["utf-8", "latin-1", "iso-8859-1", "cp1252"]
            
            for encoding in encodings:
                for sep in separators:
                    try:
                        # Tenta ler com skiprows=0 primeiro (caso haja linhas de metadata)
                        df = pd.read_csv(
                            csv_path,
                            encoding=encoding,
                            sep=sep,
                            low_memory=False
                        )
                        print(f"✓ Arquivo lido com sucesso (encoding: {encoding}, sep: '{sep}')")
                        if verbose:
                            print(f"  Shape: {df.shape}")
                            print(f"  Colunas: {df.columns.tolist()[:5]}...")
                        return df
                    except Exception as exc:
                        if verbose:
                            print(f"  Falha com encoding={encoding}, sep='{sep}': {type(exc).__name__}")
                        continue
            
            # Se chegou aqui, tenta com skiprows para pular cabeçalhos extras
            print("Tentando pular linhas iniciais...")
            for skiprows in range(1, 10):
                for encoding in encodings:
                    for sep in separators:
                        try:
                            df = pd.read_csv(
                                csv_path,
                                encoding=encoding,
                                sep=sep,
                                skiprows=skiprows,
                                low_memory=False
                            )
                            print(f"✓ Arquivo lido com sucesso (encoding: {encoding}, sep: '{sep}', skiprows: {skiprows})")
                            if verbose:
                                print(f"  Shape: {df.shape}")
                                print(f"  Colunas: {df.columns.tolist()[:5]}...")
                            return df
                        except Exception:
                            continue
        
        raise FileNotFoundError(
            f"Encontrado(s) {len(candidates)} arquivo(s) de cadastro, mas nenhum pôde ser lido. "
            "Verifique o formato do CSV ou use --verbose para mais detalhes."
        )


def normalize_column_name(col: str) -> str:
    """Normaliza nomes de coluna para uppercase."""
    return col.strip().upper()


def build_course_area_mapping(
    censo_df: pd.DataFrame,
    enade_csv: str | None = None,
) -> dict[str, Any]:
    """Cria mapeamento de CO_CURSO -> área geral CINE."""
    
    # Localiza as colunas necessárias
    cols_upper = {normalize_column_name(c): c for c in censo_df.columns}
    
    co_curso_col = cols_upper.get("CO_CURSO")
    cine_area_col = cols_upper.get("CO_CINE_AREA_GERAL")
    
    if not co_curso_col or not cine_area_col:
        print(f"Colunas disponíveis: {list(cols_upper.keys())}")
        raise ValueError(
            f"Não foram encontradas colunas CO_CURSO e/ou CO_CINE_AREA_GERAL no Censo. "
            f"CO_CURSO: {co_curso_col}, CO_CINE_AREA_GERAL: {cine_area_col}"
        )
    
    # Cria mapping: CO_CURSO -> CO_CINE_AREA_GERAL
    subset = censo_df[[co_curso_col, cine_area_col]].copy()
    subset.columns = ["CO_CURSO", "CO_CINE_AREA_GERAL"]
    subset = subset.dropna(subset=["CO_CURSO"])
    subset["CO_CURSO"] = subset["CO_CURSO"].astype(str).str.strip()
    subset["CO_CINE_AREA_GERAL"] = subset["CO_CINE_AREA_GERAL"].astype(str).str.strip()
    
    # Remove duplicatas mantendo a primeira ocorrência
    subset = subset.drop_duplicates(subset=["CO_CURSO"], keep="first")
    
    mapping = {}
    for _, row in subset.iterrows():
        curso = row["CO_CURSO"]
        # Padroniza cine_code com 2 dígitos (ex: "7" -> "07")
        cine_code = str(row["CO_CINE_AREA_GERAL"]).strip().zfill(2)
        cine_name = CINE_AREA_MAP.get(cine_code, f"Desconhecido")
        mapping[curso] = {
            "cine_code": cine_code,
            "cine_name": cine_name,
        }
    
    # Se foi passado um arquivo ENADE, faz o merge para apenas cursos presentes
    if enade_csv:
        enade_df = pd.read_csv(enade_csv, dtype=str, low_memory=False)
        curso_col = None
        for col in enade_df.columns:
            if col.lower() in ["course", "co_curso"]:
                curso_col = col
                break
        
        if curso_col:
            enade_cursos = set(
                enade_df[curso_col].astype(str).str.strip().dropna().unique()
            )
            mapping = {k: v for k, v in mapping.items() if k in enade_cursos}
            print(f"Filtrado para {len(mapping)} cursos presentes no ENADE")
    
    return {
        "source": "Censo da Educação Superior 2024 - MICRODADOS_CADASTRO_CURSOS",
        "total_courses": len(mapping),
        "cine_area_map": CINE_AREA_MAP,
        "course_to_area": mapping,
    }


def save_json(data: Any, path: str) -> None:
    """Salva dados em JSON."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"Mapeamento salvo em: {path}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Baixa Censo da Educação Superior 2024 e cria mapeamento de cursos para áreas."
    )
    parser.add_argument(
        "--censo-url",
        default=CENSO_URL_DEFAULT,
        help="URL do Censo da Educação Superior 2024 (padrão: site do INEP)",
    )
    parser.add_argument(
        "--censo-path",
        default="data/meta/censo",
        help="Pasta onde baixar/armazenar o Censo",
    )
    parser.add_argument(
        "--output",
        default="data/processed/curso_area_mapping_census.json",
        help="Arquivo JSON de saída com o mapeamento",
    )
    parser.add_argument(
        "--enade-csv",
        default=None,
        help="(Opcional) Arquivo ENADE para filtrar apenas cursos presentes",
    )
    parser.add_argument(
        "--skip-download",
        action="store_true",
        help="Pula o download e usa arquivo já existente",
    )
    parser.add_argument(
        "--insecure",
        action="store_true",
        help="Ignora verificação SSL ao baixar (não recomendado)",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Modo verbose: mostra detalhes sobre extração de arquivos",
    )
    args = parser.parse_args(argv)
    
    zip_path = os.path.join(args.censo_path, "microdados_censo_2024.zip")
    
    try:
        # Download
        if not args.skip_download:
            print(f"Baixando Censo de: {args.censo_url}")
            verify_ssl = not args.insecure
            if args.insecure:
                print("⚠ Aviso: verificação SSL desabilitada (inseguro)")
            download_file(args.censo_url, zip_path, verify=verify_ssl)
        else:
            if not os.path.exists(zip_path):
                print(f"Erro: arquivo {zip_path} não encontrado e --skip-download foi usado")
                return 1
            print(f"Usando arquivo existente: {zip_path}")
        
        # Extração
        print("Extraindo arquivo do Censo...")
        censo_df = extract_censo_cursos(zip_path, verbose=args.verbose)
        print(f"Dados do Censo carregados: {len(censo_df)} linhas")
        
        # Mapeamento
        print("Criando mapeamento de cursos...")
        mapping_data = build_course_area_mapping(censo_df, args.enade_csv)
        
        # Salvar
        save_json(mapping_data, args.output)
        print(f"\n✓ Sucesso! Mapeamento criado com {mapping_data['total_courses']} cursos")
        
        return 0
    
    except Exception as exc:
        print(f"✗ Erro: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
