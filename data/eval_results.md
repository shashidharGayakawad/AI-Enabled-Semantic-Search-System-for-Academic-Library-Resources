# Search evaluation results

Collection: 54 resources. Queries: 30 with labelled relevant resources, 4 out-of-collection.
Each query retrieves up to 10 results; metrics are averaged over queries.

### Overall (all labelled queries)

| Mode | n | P@1 | P@3 | P@5 | R@1 | R@3 | R@5 | MRR |
|---|---|---|---|---|---|---|---|---|
| keyword | 30 | 0.47 | 0.16 | 0.09 | 0.42 | 0.42 | 0.42 | 0.47 |
| semantic | 30 | 0.90 | 0.38 | 0.23 | 0.77 | 0.87 | 0.88 | 0.90 |
| hybrid | 30 | 1.00 | 0.41 | 0.25 | 0.87 | 0.97 | 0.98 | 1.00 |

### Held-out only (queries not used while building the system)

| Mode | n | P@1 | P@3 | P@5 | R@1 | R@3 | R@5 | MRR |
|---|---|---|---|---|---|---|---|---|
| keyword | 23 | 0.57 | 0.19 | 0.11 | 0.50 | 0.50 | 0.50 | 0.57 |
| semantic | 23 | 0.87 | 0.36 | 0.22 | 0.75 | 0.85 | 0.85 | 0.87 |
| hybrid | 23 | 1.00 | 0.41 | 0.24 | 0.88 | 0.98 | 0.98 | 1.00 |

### Category: paraphrase

| Mode | n | P@1 | P@3 | P@5 | R@1 | R@3 | R@5 | MRR |
|---|---|---|---|---|---|---|---|---|
| keyword | 9 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| semantic | 9 | 1.00 | 0.41 | 0.27 | 0.87 | 0.96 | 1.00 | 1.00 |
| hybrid | 9 | 1.00 | 0.41 | 0.27 | 0.87 | 0.96 | 1.00 | 1.00 |

### Category: keyword

| Mode | n | P@1 | P@3 | P@5 | R@1 | R@3 | R@5 | MRR |
|---|---|---|---|---|---|---|---|---|
| keyword | 6 | 1.00 | 0.33 | 0.20 | 1.00 | 1.00 | 1.00 | 1.00 |
| semantic | 6 | 0.50 | 0.17 | 0.10 | 0.50 | 0.50 | 0.50 | 0.50 |
| hybrid | 6 | 1.00 | 0.33 | 0.20 | 1.00 | 1.00 | 1.00 | 1.00 |

### Category: topical

| Mode | n | P@1 | P@3 | P@5 | R@1 | R@3 | R@5 | MRR |
|---|---|---|---|---|---|---|---|---|
| keyword | 9 | 0.78 | 0.26 | 0.16 | 0.67 | 0.67 | 0.67 | 0.78 |
| semantic | 9 | 1.00 | 0.44 | 0.27 | 0.81 | 0.94 | 0.94 | 1.00 |
| hybrid | 9 | 1.00 | 0.44 | 0.27 | 0.81 | 0.94 | 0.94 | 1.00 |

### Category: fulltext

| Mode | n | P@1 | P@3 | P@5 | R@1 | R@3 | R@5 | MRR |
|---|---|---|---|---|---|---|---|---|
| keyword | 6 | 0.17 | 0.06 | 0.03 | 0.08 | 0.08 | 0.08 | 0.17 |
| semantic | 6 | 1.00 | 0.44 | 0.27 | 0.83 | 1.00 | 1.00 | 1.00 |
| hybrid | 6 | 1.00 | 0.44 | 0.27 | 0.83 | 1.00 | 1.00 | 1.00 |

### Out-of-collection queries (should return nothing)

| Mode | Rejected correctly |
|---|---|
| keyword | 100% of 4 |
| semantic | 75% of 4 |
| hybrid | 75% of 4 |

### Speed (retrieval only, local database)

| Mode | Mean ms/query | Median ms |
|---|---|---|
| keyword | 15 | 15 |
| semantic | 470 | 498 |
| hybrid | 513 | 502 |

### Labelled queries that hybrid search did not answer in its top 3

None.

### Notes

- Labels were written from the documents' abstracts and full text before running the system.
- Queries marked `seen_in_dev` were run by hand while choosing the semantic similarity cutoff; use the held-out table as the honest figure.
- The collection is small (54 resources), so these numbers show the methods work and how they compare. They are not a general benchmark.
- Keyword mode requires every query term to match, which is why it scores 0 on paraphrased questions.
