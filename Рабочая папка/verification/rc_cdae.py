"""R-C: свёрточный автоэнкодер Yu et al. (models.CDAE), обучение только на кадрах роутера, PREREG_v4_approved.md §4.

Копия models.train_m2 / models.score_m2 с одним отличием — смешанной точностью (Журнал отступлений, п. 33):
веса и шаг Adam — FP32, прямой и обратный проход — FP16, масштабирование потерь; ошибка восстановления — FP32.

Обоснования строк кода (источники, цитаты, решения) — в хранилище статьи Obsidian, а не в коде.
"""
import numpy as np
import torch

from models import BATCH, CDAE, LR, MAX_EPOCHS, PATIENCE, _batches, significant


def score(model, x, device):
    """Оценка аномальности — MSE восстановления каждого окна (в FP32)."""
    model.eval()
    out = []
    with torch.no_grad():
        for i in range(0, len(x), 1024):          # ВЫБОР: 1024 — только размер порции при оценке, на результат не влияет
            xb = x[i:i + 1024].to(device)
            with torch.autocast(device.type, dtype=torch.float16):
                y = model(xb)
            out.append(torch.mean((y.float() - xb) ** 2, dim=(1, 2, 3)).cpu())
    return torch.cat(out).numpy()


def train(xtr, xva, device, seed, log):
    """Правило остановки и выбор лучших весов — как в models.train_m2."""
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    model = CDAE().to(device)
    opt = torch.optim.Adam(model.parameters(), lr=LR)
    scaler = torch.amp.GradScaler()               # динамический масштаб; шаг с переполнением пропускается
    best, best_state, wait = np.inf, None, 0
    for ep in range(MAX_EPOCHS):
        model.train()
        for b in _batches(len(xtr), rng, BATCH):
            xb = xtr[b].to(device)
            opt.zero_grad()
            with torch.autocast(device.type, dtype=torch.float16):
                y = model(xb)
            loss = torch.mean((y.float() - xb) ** 2)
            scaler.scale(loss).backward()
            scaler.step(opt)
            scaler.update()
        va = float(np.mean(score(model, xva, device)))
        sig = significant(va, best)
        log(f"    эпоха {ep}: MSE на валидации {va:.6f}" + (" (значимое улучшение)" if sig else ""))
        if va < best:                             # лучшие веса — при любом улучшении
            best = va
            best_state = {k: v.detach().clone() for k, v in model.state_dict().items()}
        wait = 0 if sig else wait + 1             # терпение сбрасывает только значимое улучшение
        if wait >= PATIENCE:
            break
    model.load_state_dict(best_state)
    return model
