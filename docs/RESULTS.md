# RetinaGuard — Model Results

I trained the RetinaGuard screening model (EfficientNet-B4) on the APTOS 2019
Blindness Detection dataset and evaluated it on a **held-out test set the model
never saw during training**. Every number below comes from
`docs/results/metrics.json`, which I produced with `python -m ml.evaluate`.

## How I trained and evaluated it

- **Dataset:** APTOS 2019 (Kaggle) — 3,662 labeled fundus images, 5 DR grades
  (0 = No DR … 4 = Proliferative DR).
- **Split:** I used a stratified train / validation / held-out test split
  (2,928 / 367 / 367), fixed with `SEED = 42` for reproducibility. The exact 367
  test image IDs are recorded in [`results/test_split.csv`](results/test_split.csv);
  none of them were seen during training, so the metrics below are honest.
- **Model:** EfficientNet-B4 (ImageNet-pretrained) with a custom 2-layer head and
  dropout 0.4.
- **Training:** AdamW + CosineAnnealingLR, a class-balanced WeightedRandomSampler
  to handle imbalance, CLAHE + augmentation, image size 380 (also the size the
  app serves at; `IMAGE_SIZE` in `ml/config.py`). I selected the best
  checkpoint by **validation quadratic weighted kappa**; early stopping triggered
  at epoch 39 (best validation QWK 0.8832).
- **Evaluation:** I computed all metrics below on the held-out test split.

## Headline metrics

| Metric | Value |
|---|---|
| Test samples | 367 |
| Accuracy | 0.8174 |
| Quadratic Weighted Kappa | 0.8866 |
| Macro F1 | 0.6508 |
| Weighted F1 | 0.8128 |
| Macro AUC (one-vs-rest) | 0.9389 |

## Per-class performance

| Grade | Precision | Recall | F1 | AUC | Support |
|---|---|---|---|---|---|
| No DR | 0.962 | 0.983 | 0.973 | 0.998 | 181 |
| Mild DR | 0.645 | 0.540 | 0.588 | 0.934 | 37 |
| Moderate DR | 0.741 | 0.800 | 0.769 | 0.940 | 100 |
| Severe DR | 0.389 | 0.368 | 0.378 | 0.896 | 19 |
| Proliferative DR | 0.600 | 0.500 | 0.545 | 0.927 | 30 |

## Confusion matrix

![Confusion matrix](results/confusion_matrix.png)

![Confusion matrix (normalized)](results/confusion_matrix_normalized.png)

## ROC curves (one-vs-rest)

![ROC curves](results/roc_curves.png)

## My honest read of these results

- A quadratic weighted kappa of **0.8866** with **0.9389 macro AUC** is a strong,
  competitive single-model result on APTOS 2019. My validation QWK (0.8832) and
  test QWK (0.8866) track closely, which is why I'm confident the model
  generalizes rather than overfits.
- The minority grades are under-represented (Severe DR n=19, Proliferative n=30),
  so their per-class metrics are lower and noisier — my Severe-DR F1 is 0.38. I'm
  reporting this openly rather than hiding it; it reflects the real class
  imbalance in APTOS and is where I'd focus future work (e.g. focal loss or
  targeted oversampling).
- These results are on the APTOS test split only. I make no cross-dataset
  generalization claim (e.g. to EyePACS) — that would need separate evaluation.
- I publish the trained checkpoint (`retinoguard_best.pth`) as a GitHub Release
  rather than committing it to git history, to keep the repository lightweight.

## Reproducing this

```bash
# 1. Train (writes backend/weights/retinoguard_best.pth + test_split.csv)
python -m ml.train --images_dir <aptos>/train_images --csv_path <aptos>/train.csv

# 2. Evaluate on the held-out split (writes docs/results/)
python -m ml.evaluate --images_dir <aptos>/train_images \
    --csv_path backend/weights/test_split.csv
```

Or run the ready-made notebook: [`notebooks/train_retinaguard_kaggle.ipynb`](../notebooks/train_retinaguard_kaggle.ipynb).
