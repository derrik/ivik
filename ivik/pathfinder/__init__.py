"""Pathfinder retrievers (Experiment 005E): ``<pool>+<ranker>+<selector>``.

Exploration (:mod:`.pool`), ranking (:mod:`.rank`) and selection
(:mod:`.select`) are independent stages composed by :mod:`.candidate`.
Standard library only; runs inside the isolated candidate worker.
"""
