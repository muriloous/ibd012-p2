# ENADE — Extração e ETL

Este repositório contém scripts para baixar microdados do ENADE (INEP), processá-los
e salvar versões processadas para análise posterior.

Estrutura criada:

- `data/raw` — arquivos brutos (.zip) baixados
- `data/processed` — artefatos processados (Parquet + metadados)
- `scripts/extract_enade.py` — script de extração (download)
- `scripts/etl_enade.py` — script de ETL (conversão para Parquet + metadados)
- `requirements.txt` — dependências Python

Como usar

1. Crie um ambiente virtual e instale dependências:

```bash
python -m venv .venv
source .venv/Scripts/activate    # Windows: .venv\Scripts\Activate.ps1 (PowerShell)
pip install -r requirements.txt
```

2. Baixe os microdados (padrão: página ENADE do INEP):

```bash
python scripts/extract_enade.py --dest data/raw
```

3. Rode o ETL para gerar Parquet e metadados:

```bash
python scripts/etl_enade.py --raw data/raw --out data/processed
```

Próximos passos sugeridos:

- Inspecionar os metadados em `data/processed` e escolher tabelas relevantes.
- Construir análises e dashboards com `pandas`, `matplotlib` e `streamlit`.
- Agregar por área, região e tipo de instituição para responder às perguntas iniciais.

## Enriquecimento com Censo da Educação Superior

Para mapear códigos de curso (`CO_CURSO`) para nomes de áreas usando dados do Censo da Educação Superior 2024:

### Passo 1: Baixar Censo e gerar mapeamento

```bash
python scripts/census_course_enrichment.py \
    --censo-url https://download.inep.gov.br/microdados/microdados_censo_da_educacao_superior_2024.zip \
    --output data/processed/curso_area_mapping_census.json \
    --enade-csv data/processed/enade_2023.csv
```

Opções:
- `--skip-download`: se o arquivo do Censo já foi baixado, pula o download
- `--enade-csv`: (opcional) filtra apenas cursos presentes no ENADE

### Passo 2: Atualizar AREA_MAP em analysis_enade.py

```bash
python scripts/update_area_map.py \
    --mapping data/processed/curso_area_mapping_census.json \
    --analysis-file scripts/analysis_enade.py
```

Para visualizar sem fazer alterações:

```bash
python scripts/update_area_map.py \
    --mapping data/processed/curso_area_mapping_census.json \
    --analysis-file scripts/analysis_enade.py \
    --dry-run
```

Opções:
- `--code-only`: usar apenas código CINE (ex: "08") em vez do nome da área
- `--dry-run`: mostra mudanças sem executar
