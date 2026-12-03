# Benchmark des modeles locaux - Sillage AI

- Date : 2026-12-03 00:27
- Machine : 23,7 Go RAM, i7-1255U, MX550 2 Go
- Cas de test : 20 | passages par cas : 1
- Mode JSON impose (format) : non

## Vue d'ensemble

| Modele | Latence med. | p95 | JSON du 1er coup | JSON apres nettoyage | Schema OK | Categorie exacte |
|---|---|---|---|---|---|---|
| `qwen2.5:3b` | 5.86 s | 7.34 s | 100.0 % | 100.0 % | 100.0 % | 65.0 % |
| `qwen2.5:7b` | 10.06 s | 11.78 s | 95.0 % | 95.0 % | 95.0 % | 90.0 % |

## Par langue

| Modele | Langue | Schema OK | Categorie exacte | Latence med. |
|---|---|---|---|---|
| `qwen2.5:3b` | ar | 100.0 % | 85.7 % | 6.41 s |
| `qwen2.5:3b` | en | 100.0 % | 50.0 % | 6.63 s |
| `qwen2.5:3b` | fr | 100.0 % | 57.1 % | 5.46 s |
| `qwen2.5:7b` | ar | 85.7 % | 85.7 % | 10.65 s |
| `qwen2.5:7b` | en | 100.0 % | 100.0 % | 8.72 s |
| `qwen2.5:7b` | fr | 100.0 % | 85.7 % | 10.18 s |

## Echecs a regarder de pres

- `qwen2.5:7b` / ar-06 (ar) : sortie non conforme
  - sortie brute : `{"category": "other", "severity": "low", "reason": "'article about a university competition without personal information'}`

## Decision (a completer a la main)

Modele retenu : 

Pourquoi : 

Limites acceptees et consequences pour le projet : 
