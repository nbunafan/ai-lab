"""Train on pre-normalized 478 x 3 landmarks. Local input and predictions stay outside Git."""
import argparse
import copy
import json
from pathlib import Path

import numpy as np
import torch
from torch import nn

LABELS = ("angry", "disgust", "fear", "happy", "neutral", "sad", "surprise")
SEEDS = (17, 42, 73)


def load(path):
    with np.load(path, allow_pickle=False) as cache:
        x = np.asarray(cache["X"], dtype=np.float32)
        y = cache["y"]
    if x.shape != (len(y), 1434) or y.ndim != 1 or not np.isfinite(x).all():
        raise ValueError("Expected finite N x 1434 coordinates and one label per row")
    if y.dtype.kind not in "ui" or set(y) != set(range(len(LABELS))):
        raise ValueError("Labels must cover 0 through 6")
    return torch.from_numpy(x), torch.as_tensor(y, dtype=torch.long)


def split(y):
    """Hold out a fixed 15% per class before computing the normalization statistics."""
    rng = np.random.default_rng(2026)
    train, validation = [], []
    for label in range(len(LABELS)):
        ids = rng.permutation(np.flatnonzero(y.numpy() == label))
        pivot = max(1, round(0.15 * len(ids)))
        train.extend(ids[pivot:])
        validation.extend(ids[:pivot])
    return train, validation


def scores(y, prediction):
    cm = torch.bincount(7 * y + prediction, minlength=49).view(7, 7).double()
    tp = cm.diag()
    f1 = 2 * tp / (cm.sum(0) + cm.sum(1)).clamp(min=1)
    return {"accuracy": (tp.sum() / cm.sum()).item(), "macro_f1": f1.mean().item()}


class MeshMLP(nn.Module):
    def __init__(self):
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(1434, 256, bias=False), nn.BatchNorm1d(256), nn.GELU(), nn.Dropout(0.4),
            nn.Linear(256, 128, bias=False), nn.BatchNorm1d(128), nn.GELU(), nn.Dropout(0.25),
            nn.Linear(128, 7),
        )

    def forward(self, x):
        return self.net(x)


def fit(x, y, dev_x, dev_y, seed):
    torch.manual_seed(seed)
    model = MeshMLP()
    # Temper the inverse-frequency weights to keep rare classes from dominating the loss.
    weights = torch.bincount(y).float().rsqrt()
    loss_fn = nn.CrossEntropyLoss(weight=weights / weights.mean(), label_smoothing=0.03)
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.002, weight_decay=0.01)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, 45)
    best, best_epoch, state = -1, 0, None
    for epoch in range(1, 46):
        model.train()
        for idx in torch.randperm(y.numel()).split(256):
            if len(idx) == 1:
                continue
            optimizer.zero_grad(set_to_none=True)
            loss = loss_fn(model(x[idx]), y[idx])
            loss.backward()
            optimizer.step()
        scheduler.step()
        model.eval()
        with torch.inference_mode():
            current = scores(dev_y, model(dev_x).argmax(1))["macro_f1"]
        if current > best:
            state = copy.deepcopy(model.state_dict())
            best_epoch, best = epoch, current
        if epoch - best_epoch >= 8:
            break
    model.load_state_dict(state)
    return model.eval(), {"seed": seed, "epoch": best_epoch, "validation_macro_f1": best}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--train", type=Path, required=True)
    parser.add_argument("--test", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True, help="Private output directory")
    parser.add_argument("--threads", type=int, default=3)
    args = parser.parse_args()
    if args.train.resolve() == args.test.resolve():
        parser.error("Use two independent splits")
    torch.set_num_threads(args.threads)
    torch.use_deterministic_algorithms(True)
    args.out.mkdir(parents=True, exist_ok=True)
    x, y = load(args.train)
    train, dev = split(y)
    sd, mu = torch.std_mean(x[train], dim=0)

    def normalize(batch):
        return ((batch - mu) / sd.clamp(min=1e-4)).clamp(-6, 6)

    x = normalize(x)
    models, rows = [], []
    for seed in SEEDS:
        model, record = fit(x[train], y[train], x[dev], y[dev], seed)
        models.append(model)
        rows.append(record)
        print(record, flush=True)
    # The test cache enters only after all checkpoints have been selected.
    test_x, test_y = load(args.test)
    test_x = normalize(test_x)
    with torch.inference_mode():
        probs = torch.stack([m(test_x).softmax(1) for m in models])
        for row, p in zip(rows, probs):
            row["test"] = scores(test_y, p.argmax(1))
        mean = probs.mean(0)
    result = {"torch": str(torch.__version__), "numpy": np.__version__,
              "train": len(train), "validation": len(dev), "test": len(test_y),
              "models": rows, "probability_average": scores(test_y, mean.argmax(1))}
    np.save(args.out / "torch_mean.npy", mean.numpy(), allow_pickle=False)
    (args.out / "report.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
