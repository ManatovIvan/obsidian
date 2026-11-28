"""R-B: одноклассовая CNN — One-Class Deep SVDD (Ruff et al.) на сети «Homegrown», PREREG_v4_approved.md §4.

Порядок: предобучение автоэнкодера (DCAE) -> веса кодировщика переносятся в φ -> центр c -> обучение
Deep SVDD. Оценка аномальности — ‖φ(x) − c‖².

Обоснования строк кода (источники, цитаты, решения) — в хранилище статьи Obsidian, а не в коде.
"""
import numpy as np
import torch
from torch import nn

BATCH = 200
WEIGHT_DECAY = 1e-6
LR = (1e-4, 1e-5)                                 # два этапа: поиск и дообучение
EPOCHS_SVDD = (150, 100)
EPOCHS_DCAE = (250, 100)
LEAK = 0.1
REP = 80                                          # размер представления φ — последний скрытый слой Homegrown


def _bn1(n):
    return nn.BatchNorm1d(n, affine=False)        # без обучаемого сдвига (ВЫБОР, см. предрегистрацию)


class Encoder(nn.Module):
    """φ: Homegrown без смещений и без dropout; две свёртки по 50 фильтров (1×7 и 2×7), слои 256 и 80.
    Свёртки записаны через Conv1d (Журнал отступлений, п. 33): 1×7 — одна и та же свёртка по строке I и по
    строке Q; 2×7 — свёртка по 100 входам (50 каналов × строки I, Q), вход k = 2·канал + строка."""

    def __init__(self, length):
        super().__init__()
        self.length = length
        self.flat = 50 * (length - 12)            # две свёртки без дополнения укорачивают вход на 6 + 6
        self.c1 = nn.Conv1d(1, 50, 7, bias=False)
        self.b1 = _bn1(50)
        self.c2 = nn.Conv1d(100, 50, 7, bias=False)
        self.b2 = _bn1(50)
        self.act = nn.LeakyReLU(LEAK)
        self.fc = nn.Sequential(
            nn.Flatten(),
            nn.Linear(self.flat, 256, bias=False), _bn1(256), nn.LeakyReLU(LEAK),
            nn.Linear(256, REP, bias=False))      # ВЫБОР: выход φ — линейный, без BN и активации

    def forward(self, x):                         # x: (N, 1, 2, L)
        n, L = x.shape[0], self.length
        h = self.c1(x.reshape(n * 2, 1, L)).view(n, 2, 50, L - 6).transpose(1, 2)   # (N, 50, 2, L−6)
        h = self.act(self.b1(h.reshape(n, 50, 2 * (L - 6)))).view(n, 50, 2, L - 6)  # BN — по каналу, как BatchNorm2d
        h = self.act(self.b2(self.c2(h.reshape(n, 100, L - 6))))                    # (N, 50, L−12)
        return self.fc(h)


class Decoder(nn.Module):
    """Зеркало кодировщика: полносвязные 80 -> 256 -> 50·(L−12), затем транспонированные свёртки 2×7 и 1×7
    (через ConvTranspose1d, как в кодировщике)."""

    def __init__(self, length):
        super().__init__()
        self.length = length
        self.fc = nn.Sequential(
            nn.Linear(REP, 256, bias=False), _bn1(256), nn.LeakyReLU(LEAK),
            nn.Linear(256, 50 * (length - 12), bias=False), _bn1(50 * (length - 12)), nn.LeakyReLU(LEAK))
        self.d2 = nn.ConvTranspose1d(50, 100, 7, bias=False)
        self.b2 = _bn1(50)
        self.act = nn.LeakyReLU(LEAK)
        self.d1 = nn.ConvTranspose1d(50, 1, 7, bias=False)   # ВЫБОР: выход линейный — вход не ограничен диапазоном

    def forward(self, z):
        n, L = z.shape[0], self.length
        h = self.d2(self.fc(z).view(n, 50, L - 12))                                 # (N, 100, L−6)
        h = self.act(self.b2(h.reshape(n, 50, 2 * (L - 6)))).view(n, 50, 2, L - 6)
        h = h.transpose(1, 2).reshape(n * 2, 50, L - 6)                             # строки I, Q — отдельно
        return self.d1(h).view(n, 1, 2, L)


def _glorot(module):
    for m in module.modules():
        if isinstance(m, (nn.Conv1d, nn.ConvTranspose1d, nn.Linear)):
            nn.init.xavier_uniform_(m.weight)     # равномерная инициализация Glorot


def _run(params, loss_fn, x, epochs, rng, device, log, tag):
    """Adam с параметрами по умолчанию, затухание весов λ, два этапа скорости обучения.
    Смешанная точность (Журнал отступлений, п. 33): веса и шаг Adam — FP32, проход — FP16, масштабирование потерь."""
    opt = torch.optim.Adam(params, lr=LR[0], weight_decay=WEIGHT_DECAY)
    scaler = torch.amp.GradScaler()               # динамический масштаб; шаг с переполнением пропускается
    ep_total = 0
    for lr, n_ep in zip(LR, epochs):
        for g in opt.param_groups:
            g["lr"] = lr
        for _ in range(n_ep):
            perm = rng.permutation(len(x))
            tot = 0.0
            for i in range(0, len(x), BATCH):
                xb = x[perm[i:i + BATCH]].to(device)
                opt.zero_grad()
                with torch.autocast(device.type, dtype=torch.float16):
                    loss = loss_fn(xb)
                scaler.scale(loss).backward()
                scaler.step(opt)
                scaler.update()
                tot += float(loss.detach()) * len(xb)
            ep_total += 1
            if ep_total % 10 == 0 or ep_total == sum(epochs):
                log(f"    {tag} эпоха {ep_total}: потеря {tot / len(x):.6g}")


def _forward_all(model, x, device):
    model.eval()
    out = []
    with torch.no_grad():
        for i in range(0, len(x), 1024):          # ВЫБОР: 1024 — только размер порции при оценке, на результат не влияет
            with torch.autocast(device.type, dtype=torch.float16):
                out.append(model(x[i:i + 1024].to(device)).float().cpu())   # представления — в FP32
    return torch.cat(out)


def train(x, device, seed, log):
    """x — тензор (N, 1, 2, L) кадров роутера. Возвращает (φ, c)."""
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    enc, dec = Encoder(x.shape[-1]).to(device), Decoder(x.shape[-1]).to(device)
    _glorot(enc)
    _glorot(dec)
    ae = nn.Sequential(enc, dec)
    ae.train()
    _run(ae.parameters(), lambda xb: torch.mean((ae(xb).float() - xb) ** 2), x, EPOCHS_DCAE, rng, device, log, "DCAE")
    c = _forward_all(enc, x, device).mean(dim=0).to(device)   # центр — среднее представлений после прямого прохода
    enc.train()
    _run(enc.parameters(), lambda xb: torch.mean(torch.sum((enc(xb).float() - c) ** 2, dim=1)), x, EPOCHS_SVDD, rng,
         device, log, "SVDD")
    return enc, c


def score(enc, c, x, device):
    """Оценка аномальности — квадрат расстояния представления до центра."""
    z = _forward_all(enc, x, device).to(device)
    return torch.sum((z - c) ** 2, dim=1).cpu().numpy()
