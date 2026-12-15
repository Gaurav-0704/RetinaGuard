# ============================================================
#  ml/model.py — RetinaGuard Model Architecture
#
#  Upgrade summary vs original (ResNet-34):
#  ┌─────────────────┬──────────────────────────────────────┐
#  │ Original        │ RetinaGuard Upgrade                  │
#  ├─────────────────┼──────────────────────────────────────┤
#  │ ResNet-34       │ EfficientNet-B4 (pre-trained)        │
#  │ Fixed head      │ Adaptive avg pool + custom head      │
#  │ Dropout 0.2/0.5 │ Dropout 0.4 (tuned)                 │
#  │ SGD optimizer   │ AdamW + CosineAnnealingLR            │
#  │ Fixed 45 epochs │ Early stopping + LR scheduling       │
#  └─────────────────┴──────────────────────────────────────┘
#
#  EfficientNet-B4 was chosen because it:
#  • Has ~19M params (vs ResNet-34's 21M) but higher accuracy
#  • Compound scaling (depth + width + resolution simultaneously)
#  • Consistently wins DR grading benchmarks on Kaggle
# ============================================================

import torch
import torch.nn as nn

try:
    # torchvision >= 0.13
    from torchvision.models import efficientnet_b4, EfficientNet_B4_Weights
    _USE_NEW_API = True
except ImportError:
    from torchvision.models import efficientnet_b4
    _USE_NEW_API = False

from ml.config import NUM_CLASSES, DROPOUT_RATE, IMAGE_SIZE


def build_model(pretrained: bool = True) -> nn.Module:
    """
    Build and return the RetinaGuard classifier.

    Architecture:
        EfficientNet-B4 backbone (ImageNet pre-trained)
        └── AdaptiveAvgPool2d (built-in)
        └── Dropout(0.4)
        └── Linear(1792, 512)
        └── SiLU activation
        └── Dropout(0.4)
        └── Linear(512, NUM_CLASSES)

    Returns
    -------
    nn.Module  –  model on CPU (move to device in calling code)
    """
    if _USE_NEW_API and pretrained:
        weights = EfficientNet_B4_Weights.IMAGENET1K_V1
        model = efficientnet_b4(weights=weights)
    else:
        model = efficientnet_b4(pretrained=pretrained)

    # EfficientNet-B4 classifier is:  Dropout → Linear(1792, 1000)
    in_features = model.classifier[1].in_features   # 1792

    model.classifier = nn.Sequential(
        nn.Dropout(p=DROPOUT_RATE),
        nn.Linear(in_features, 512),
        nn.SiLU(),
        nn.Dropout(p=DROPOUT_RATE),
        nn.Linear(512, NUM_CLASSES),
    )

    return model


def _numpy_scalar_globals() -> list:
    """
    The only non-tensor objects our checkpoints contain are numpy scalars
    (e.g. val_qwk as np.float64). I allow-list exactly those types so the
    checkpoint loads with weights_only=True: no arbitrary pickle execution.
    """
    import numpy as np

    core = getattr(np, "_core", None) or np.core  # numpy 2.x / 1.x
    allowed = [core.multiarray.scalar, np.dtype]
    dtypes = getattr(np, "dtypes", None)  # numpy >= 1.25
    if dtypes is not None:
        allowed += [dtypes.Float64DType, dtypes.Float32DType, dtypes.Int64DType]
    return allowed


def _safe_load_checkpoint(weights_path: str, device: torch.device):
    """torch.load with weights_only=True plus a minimal numpy allow-list."""
    with torch.serialization.safe_globals(_numpy_scalar_globals()):
        return torch.load(weights_path, map_location=device, weights_only=True)


def checkpoint_image_size(checkpoint) -> int | None:
    """Image size recorded in a checkpoint, if the training run saved one."""
    if isinstance(checkpoint, dict):
        size = checkpoint.get("image_size")
        return int(size) if size is not None else None
    return None


def load_trained_model(weights_path: str, device: torch.device) -> nn.Module:
    """
    Load a previously saved RetinaGuard model checkpoint.

    Parameters
    ----------
    weights_path : str  –  path to the .pth checkpoint file
    device       : torch.device

    Returns
    -------
    nn.Module  –  model in eval mode on the given device
    """
    model = build_model(pretrained=False)
    checkpoint = _safe_load_checkpoint(weights_path, device)

    trained_size = checkpoint_image_size(checkpoint)
    if trained_size is not None and trained_size != IMAGE_SIZE:
        raise ValueError(
            f"Checkpoint was trained at {trained_size}px but ml/config.py "
            f"IMAGE_SIZE is {IMAGE_SIZE}px. Inference must use the training "
            f"resolution; update IMAGE_SIZE."
        )

    # Support both raw state_dict and wrapped {"model_state": ...} saves
    if isinstance(checkpoint, dict) and "model_state" in checkpoint:
        model.load_state_dict(checkpoint["model_state"])
    else:
        model.load_state_dict(checkpoint)

    model.to(device)
    model.eval()
    return model


def get_device() -> torch.device:
    """Return CUDA device if available, else CPU."""
    return torch.device("cuda" if torch.cuda.is_available() else "cpu")
