#!/usr/bin/env python3
"""Atualiza AREA_MAP em analysis_enade.py usando dados do Censo.

Este script lê o mapeamento gerado por census_course_enrichment.py
e atualiza o dicionário AREA_MAP em analysis_enade.py.

Uso:
    python scripts/update_area_map.py \
        --mapping data/processed/curso_area_mapping_census.json \
        --analysis-file scripts/analysis_enade.py
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any


def load_mapping(json_path: str) -> dict[str, Any]:
    """Carrega mapeamento do JSON gerado pelo census_course_enrichment."""
    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return data.get("course_to_area", {})


def generate_area_map_dict(mapping: dict[str, Any], code_only: bool = False) -> str:
    """Gera string Python representando AREA_MAP."""
    if not mapping:
        return "AREA_MAP = {\n    # Vazio\n}\n"
    
    lines = ["AREA_MAP = {"]
    for curso, info in sorted(mapping.items()):
        if code_only:
            value = info.get("cine_code", "")
        else:
            value = info.get("cine_name", "Desconhecido")
        
        # Escapa aspas no valor
        value = value.replace('"', '\\"')
        lines.append(f'    "{curso}": "{value}",')
    
    lines.append("}")
    return "\n".join(lines)


def update_analysis_file(
    analysis_file: str,
    mapping: dict[str, Any],
    code_only: bool = False,
) -> bool:
    """Atualiza AREA_MAP no arquivo analysis_enade.py."""
    
    with open(analysis_file, "r", encoding="utf-8") as f:
        content = f.read()
    
    # Encontra e substitui o AREA_MAP
    pattern = r"AREA_MAP\s*=\s*\{[^}]*\}"
    new_map = generate_area_map_dict(mapping, code_only)
    
    new_content = re.sub(pattern, new_map, content, flags=re.DOTALL)
    
    if new_content == content:
        print("⚠ AREA_MAP não foi encontrado no arquivo. Tentando inserção...")
        # Tenta inserir após os imports
        pattern = r"(SEX_MAP\s*=\s*\{[^}]*\})"
        replacement = r"\1\n\n" + new_map
        new_content = re.sub(pattern, replacement, content, flags=re.DOTALL)
    
    if new_content == content:
        print("✗ Não foi possível atualizar o arquivo.")
        return False
    
    with open(analysis_file, "w", encoding="utf-8") as f:
        f.write(new_content)
    
    print(f"✓ AREA_MAP atualizado em {analysis_file}")
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Atualiza AREA_MAP em analysis_enade.py com dados do Censo."
    )
    parser.add_argument(
        "--mapping",
        default="data/processed/curso_area_mapping_census.json",
        help="Arquivo JSON com mapeamento de cursos (output do census_course_enrichment.py)",
    )
    parser.add_argument(
        "--analysis-file",
        default="scripts/analysis_enade.py",
        help="Arquivo analysis_enade.py a atualizar",
    )
    parser.add_argument(
        "--code-only",
        action="store_true",
        help="Usar apenas código CINE em vez do nome da área",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Mostra o que seria modificado sem fazer alterações",
    )
    args = parser.parse_args(argv)
    
    try:
        print(f"Carregando mapeamento de: {args.mapping}")
        mapping = load_mapping(args.mapping)
        print(f"Carregados {len(mapping)} cursos")
        
        new_map = generate_area_map_dict(mapping, args.code_only)
        
        if args.dry_run:
            print("\n--- Novo AREA_MAP (primeiros 500 caracteres): ---")
            print(new_map[:500])
            print("...\n")
            return 0
        
        if update_analysis_file(args.analysis_file, mapping, args.code_only):
            return 0
        else:
            return 1
    
    except Exception as exc:
        print(f"✗ Erro: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
