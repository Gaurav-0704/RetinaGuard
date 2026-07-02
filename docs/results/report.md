# RetinaGuard — Evaluation Results

Held-out test set: **367 images** the model never saw during training. Checkpoint: `retinoguard_best.pth`.

## Headline metrics

| Metric | Value |
|---|---|
| Accuracy | 0.8174 |
| Quadratic Weighted Kappa | 0.8866 |
| Macro F1 | 0.6508 |
| Weighted F1 | 0.8128 |
| Macro AUC (OvR) | 0.9389 |

## Per-class performance

| Grade | Precision | Recall | F1 | AUC | Support |
|---|---|---|---|---|---|
| No DR | 0.962 | 0.983 | 0.973 | 0.998 | 181 |
| Mild DR | 0.645 | 0.540 | 0.588 | 0.9337 | 37 |
| Moderate DR | 0.741 | 0.800 | 0.769 | 0.9399 | 100 |
| Severe DR | 0.389 | 0.368 | 0.378 | 0.8959 | 19 |
| Proliferative DR | 0.600 | 0.500 | 0.545 | 0.9269 | 30 |

## Confusion matrix

![Confusion matrix](confusion_matrix.png)

![Confusion matrix (normalized)](confusion_matrix_normalized.png)

## ROC curves (one-vs-rest)

![ROC curves](roc_curves.png)
