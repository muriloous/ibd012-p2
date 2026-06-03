#!/usr/bin/env python3
"""Extrai arquivos de microdados do ENADE (INEP) e salva em data/raw.

Uso:
    python scripts/extract_enade.py --url <pagina_enade> --dest data/raw

O script baixa arquivos .zip encontrados na página especificada.
"""
from __future__ import annotations

import argparse
import os
import sys
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup
from tqdm import tqdm
from requests.exceptions import SSLError, RequestException

# controla tentativa insegura (sem verificação SSL)
ALLOW_INSECURE = False

# Links oficiais sugeridos (fornecidos pelo usuário)
DEFAULT_LINKS = [
    "https://download.inep.gov.br/microdados/microdados_enade_2023.zip",
    # "https://download.inep.gov.br/microdados/microdados_enade_2022_LGPD.rar",
    # "https://download.inep.gov.br/microdados/microdados_enade_2021.zip",
    # "https://download.inep.gov.br/microdados/microdados_enade_2019_LGPD.zip",
    # "https://download.inep.gov.br/microdados/microdados_enade_2018_LGPD.zip",
    # "https://download.inep.gov.br/microdados/microdados_enade_2017_LGPD.zip",
]


def make_dest(dest: str) -> None:
    os.makedirs(dest, exist_ok=True)


def fetch_page(url: str) -> str:
    resp = requests.get(url, timeout=30)
    resp.raise_for_status()
    return resp.text


def find_zip_links(html: str, base_url: str) -> list[str]:
    soup = BeautifulSoup(html, "lxml")
    links = []
    for a in soup.find_all("a", href=True):
        href = a["href"]
        # normalize
        full = urljoin(base_url, href)
        lower = full.lower()
        # aceitar .zip e .rar
        if lower.endswith(".zip") or lower.endswith(".rar") or (
            "microdados" in lower and (lower.endswith(".zip") or lower.endswith(".rar"))
        ):
            links.append(full)
    # dedupe while preserving order
    seen = set()
    out = []
    for l in links:
        if l not in seen:
            seen.add(l)
            out.append(l)
    return out


def filename_from_url(url: str) -> str:
    path = urlparse(url).path
    return os.path.basename(path)


def download(url: str, dest_folder: str) -> str:
    fname = filename_from_url(url)
    dest_path = os.path.join(dest_folder, fname)
    if os.path.exists(dest_path):
        print(f"Pulando arquivo existente: {fname}")
        return dest_path
    try:
        with requests.get(url, stream=True, timeout=60) as r:
            r.raise_for_status()
            total = int(r.headers.get("content-length", 0))
            with open(dest_path, "wb") as f, tqdm(
                total=total, unit="B", unit_scale=True, desc=f"Baixando {fname}",
            ) as bar:
                for chunk in r.iter_content(chunk_size=8192):
                    if chunk:
                        f.write(chunk)
                        bar.update(len(chunk))

    except SSLError as e:
        print(f"Erro SSL ao baixar {url}: {e}")
        if ALLOW_INSECURE:
            print("Tentando novamente sem verificação de certificado (inseguro)...")
            with requests.get(url, stream=True, timeout=60, verify=False) as r:
                r.raise_for_status()
                total = int(r.headers.get("content-length", 0))
                with open(dest_path, "wb") as f, tqdm(
                    total=total, unit="B", unit_scale=True, desc=f"Baixando {fname} (inseguro)",
                ) as bar:
                    for chunk in r.iter_content(chunk_size=8192):
                        if chunk:
                            f.write(chunk)
                            bar.update(len(chunk))
        else:
            print("Use --insecure para permitir downloads ignorando erros de certificado SSL.")
            raise
    except RequestException as e:
        print(f"Erro na requisição ao baixar {url}: {e}")
        raise

    return dest_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Baixa microdados ENADE para data/raw")
    parser.add_argument(
        "--url",
        default="https://www.gov.br/inep/pt-br/acesso-a-informacao/dados-abertos/microdados/enade",
        help="Página do INEP contendo os links (padrão: página ENADE)",
    )
    parser.add_argument("--dest", default="data/raw", help="Pasta destino para os zips")
    parser.add_argument(
        "--insecure",
        action="store_true",
        help="Ignorar verificação SSL ao baixar (não recomendado)",
    )
    args = parser.parse_args(argv)

    global ALLOW_INSECURE
    ALLOW_INSECURE = bool(args.insecure)

    make_dest(args.dest)

    # Se a URL for a página padrão do INEP, usar os links oficiais fornecidos
    if args.url == "https://www.gov.br/inep/pt-br/acesso-a-informacao/dados-abertos/microdados/enade":
        links = DEFAULT_LINKS
        print("Usando lista oficial de links definidos no script.")
    else:
        print(f"Buscando links em: {args.url}")
        html = fetch_page(args.url)
        links = find_zip_links(html, args.url)
    if not links:
        print("Nenhum arquivo .zip encontrado na página.")
        return 1

    print(f"Encontrados {len(links)} arquivos. Iniciando download...")
    for link in links:
        try:
            download(link, args.dest)
        except Exception as e:
            print(f"Erro ao baixar {link}: {e}")

    print("Download finalizado.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
