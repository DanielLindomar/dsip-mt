# -*- coding: utf-8 -*-
"""Pasta do projeto: variável DSIP_PROJETO ou _local/pasta_do_projeto.txt, que fica fora do repositório."""
import io
import os

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def pasta_projeto():
    pasta = os.environ.get("DSIP_PROJETO", "").strip()
    arq = os.path.join(RAIZ, "_local", "pasta_do_projeto.txt")
    if not pasta and os.path.isfile(arq):
        pasta = io.open(arq, encoding="utf-8").readline().strip()
    if not pasta or not os.path.isdir(pasta):
        raise SystemExit("Informe a pasta do projeto em DSIP_PROJETO ou em _local/pasta_do_projeto.txt.")
    return pasta
