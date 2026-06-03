#!/usr/bin/env python3
"""ETL básico para os microdados ENADE.

O script procura arquivos .zip em `data/raw`, extrai CSVs, converte para Parquet
e grava os artefatos em `data/processed` junto com metadados simples.

Uso:
    python scripts/etl_enade.py --raw data/raw --out data/processed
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

import pandas as pd

# tentar suportar RAR quando a biblioteca estiver disponível
try:
    import rarfile  # type: ignore
    RAR_AVAILABLE = True
except Exception:
    RAR_AVAILABLE = False


def make_dest(path: str) -> None:
    os.makedirs(path, exist_ok=True)


def safe_read_csv(path: str) -> pd.DataFrame:
    # tenta leituras comuns e cai para alternativas se falhar
    try:
        return pd.read_csv(path, sep=";", encoding="latin-1", low_memory=False)
    except Exception:
        try:
            return pd.read_csv(path, sep=",", encoding="utf-8", low_memory=False)
        except Exception:
            # fallback genérico (pode ser lento)
            return pd.read_csv(path, encoding="latin-1", low_memory=False)


def _clean_columns(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    new_cols = []
    for c in df.columns:
        nc = re.sub(r"\s+", "_", c.strip().lower())
        nc = re.sub(r"[^0-9a-z_]+", "", nc)
        new_cols.append(nc)
    df.columns = new_cols
    return df


def _clean_name(column_name: str) -> str:
    nc = re.sub(r"\s+", "_", column_name.strip().lower())
    nc = re.sub(r"[^0-9a-z_]+", "", nc)
    return nc


def _find_column(cols: list[str], candidates: list[str]) -> str | None:
    lower_cols = [c.lower() for c in cols]
    for cand in candidates:
        cand_lower = cand.lower()
        for i, c in enumerate(lower_cols):
            if cand_lower in c:
                return cols[i]
    return None


def _extract_year_from_name(name: str) -> str | None:
    m = re.search(r"(19|20)\d{2}", name)
    return m.group(0) if m else None


def _find_file_and_column(header_map: dict[str, dict[str, str]], candidates: list[str]) -> tuple[str, str] | tuple[None, None]:
    for file_name, col_map in header_map.items():
        for cand in candidates:
            for clean_name, original_name in col_map.items():
                if cand in clean_name:
                    return file_name, original_name
    return None, None


def process_zip(zip_path: str, out_dir: str) -> list[str]:
    """Processa um arquivo .zip ou .rar e produz um CSV unificado por ano.

    Retorna a lista de arquivos gerados.
    """
    processed_files: list[str] = []
    base = Path(zip_path).stem
    year = _extract_year_from_name(base) or _extract_year_from_name(str(zip_path)) or "unknown"

    with tempfile.TemporaryDirectory() as tmp:
        if zip_path.lower().endswith('.zip'):
            with zipfile.ZipFile(zip_path, "r") as z:
                z.extractall(tmp)
                zip_root = z
        elif zip_path.lower().endswith('.rar'):
            if not RAR_AVAILABLE:
                print(f"Arquivo RAR encontrado ({zip_path}) mas suporte a RAR não está disponível. Instale 'rarfile' e o utilitário unrar.")
                return processed_files
            with rarfile.RarFile(zip_path) as r:
                r.extractall(tmp)
                zip_root = r
        else:
            print(f"Formato não suportado: {zip_path}")
            return processed_files

        csv_files = []
        for root, _, files in os.walk(tmp):
            for f in files:
                if f.lower().endswith(('.csv', '.txt')):
                    csv_files.append(os.path.join(root, f))

        if not csv_files:
            print(f"Nenhum CSV encontrado em {zip_path}")
            return processed_files

        # detectar arquivos relevantes pelo cabeçalho
        header_map: dict[str, dict[str, str]] = {}
        for file_path in csv_files:
            for sep, enc in [(';', 'latin-1'), (',', 'utf-8'), (',', 'latin-1')]:
                try:
                    df = pd.read_csv(file_path, sep=sep, encoding=enc, nrows=0, low_memory=False)
                    header_map[file_path] = {_clean_name(c): c for c in df.columns}
                    break
                except Exception:
                    continue

        if not header_map:
            print(f"Não foi possível detectar cabeçalhos em nenhum arquivo de {zip_path}")
            return processed_files

        field_patterns = {
            'year': ['nu_ano'],
            'score': ['nt_ger', 'nt_fg', 'nt_g', 'nt_obj', 'nt_ce'],
            'area': ['co_grupo', 'co_modalidade'],
            'region': ['co_regiao_curso', 'co_uf_curso', 'co_regiao', 'co_uf'],
            'admin': ['co_categad', 'co_orgacad'],
            'sex': ['tp_sexo'],
            'age': ['nu_idade'],
            'course': ['co_curso'],
            'institution': ['co_ies'],
            'uf': ['co_uf_curso', 'co_uf'],
        }

        file_column_map: dict[str, dict[str, str]] = {}
        for out_field, patterns in field_patterns.items():
            file_path, col = _find_file_and_column(header_map, patterns)
            if file_path and col:
                file_column_map.setdefault(file_path, {})[out_field] = col

        if 'year' not in {col for columns in file_column_map.values() for col in columns}:
            print('Não foi possível localizar coluna de ano no arquivo ENADE.')

        if not file_column_map:
            print(f"Nenhum campo relevante detectado em {zip_path}")
            return processed_files

        out_csv = os.path.join(out_dir, f"enade_{year}.csv")
        data_frames: list[pd.DataFrame] = []
        for file_path, mapping in file_column_map.items():
            usecols = list(mapping.values())
            df = None
            for sep, enc in [(';', 'latin-1'), (',', 'utf-8'), (',', 'latin-1')]:
                try:
                    df = pd.read_csv(file_path, sep=sep, encoding=enc, usecols=usecols, low_memory=False)
                    break
                except Exception:
                    continue
            if df is None:
                print(f"Falha ao ler {file_path} com as colunas {usecols}; pulando.")
                continue
            df = _clean_columns(df)
            rename_map = {_clean_name(src_col): out_field for out_field, src_col in mapping.items()}
            df = df.rename(columns=rename_map)
            data_frames.append(df)

        if not data_frames:
            print(f"Nenhum dado processado para {zip_path}")
            return processed_files

        final = pd.concat(data_frames, axis=1)
        final = final.loc[:, ~final.columns.duplicated()]
        if 'year' not in final.columns or final['year'].isna().all():
            final['year'] = int(year) if year.isdigit() else year
        if 'score' in final.columns:
            final['score'] = pd.to_numeric(final['score'], errors='coerce')
        if 'age' in final.columns:
            final['age'] = pd.to_numeric(final['age'], errors='coerce')

        columns_order = ['year', 'score', 'area', 'region', 'admin', 'sex', 'age', 'course', 'institution', 'uf']
        final = final[[c for c in columns_order if c in final.columns]]
        final.to_csv(out_csv, index=False, encoding='utf-8')

        processed_files.append(out_csv)
        meta = {
            'source_archive': os.path.basename(zip_path),
            'year': year,
            'rows': int(final.shape[0]),
            'columns': list(final.columns),
            'sample_head': final.head(5).to_dict(orient='list'),
        }
        meta_path = os.path.join(out_dir, f"enade_{year}_meta.json")
        with open(meta_path, 'w', encoding='utf-8') as mh:
            json.dump(meta, mh, ensure_ascii=False, indent=2)

    return processed_files


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ETL: converte microdados ENADE para data/processed")
    parser.add_argument("--raw", default="data/raw", help="Pasta onde estão os zips brutos")
    parser.add_argument("--out", default="data/processed", help="Pasta destino para dados processados")
    args = parser.parse_args(argv)

    raw = Path(args.raw)
    out = Path(args.out)
    make_dest(out)

    # pegar zips e rars
    zips = list(raw.glob('*.zip'))
    rars = list(raw.glob('*.rar')) if RAR_AVAILABLE else []
    if not zips and not rars:
        print(f"Nenhum arquivo .zip ou .rar encontrado em {raw}")
        return 1

    all_processed: list[str] = []
    for z in zips + rars:
        print(f"Iniciando ETL para {z.name}")
        processed = process_zip(str(z), str(out))
        all_processed.extend(processed)

    print("ETL finalizado. Arquivos processados:")
    for p in all_processed:
        print(f" - {p}")

    return 0


if __name__ == '__main__':
    raise SystemExit(main())
