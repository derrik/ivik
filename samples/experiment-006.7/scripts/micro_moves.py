import time, torch
dev = "cuda"
def kv(n): return [(torch.randn(1, 8, n, 128, dtype=torch.bfloat16, device=dev),
                    torch.randn(1, 8, n, 128, dtype=torch.bfloat16, device=dev)) for _ in range(36)]
def t(f, R=5):
    f(); torch.cuda.synchronize(); s = []
    for _ in range(R):
        torch.cuda.synchronize(); a = time.perf_counter(); f(); torch.cuda.synchronize(); s.append(time.perf_counter() - a)
    return sorted(s)[len(s)//2]
BPT = 147456
for n in (64, 256, 1024, 2048):
    x = kv(n); mb = n * BPT / 1e6
    d2h_pin = t(lambda: [(k.to("cpu").pin_memory(), v.to("cpu").pin_memory()) for k, v in x])
    d2h = t(lambda: [(k.to("cpu"), v.to("cpu")) for k, v in x])
    bufs = [(torch.empty_like(k, device="cpu").pin_memory(), torch.empty_like(v, device="cpu").pin_memory()) for k, v in x]
    d2h_pre = t(lambda: [(b[0].copy_(k), b[1].copy_(v)) for (k, v), b in zip(x, bufs)])
    h = [(k.to("cpu").pin_memory(), v.to("cpu").pin_memory()) for k, v in x]
    h2d = t(lambda: [(k.to(dev, non_blocking=True), v.to(dev, non_blocking=True)) for k, v in h])
    clone = t(lambda: [(k.clone(), v.clone()) for k, v in x])
    print("n=%5d %7.1fMB d2h+pin %.1fms d2h %.1fms d2h-prealloc %.1fms h2d %.1fms clone %.2fms" % (
        n, mb, 1e3*d2h_pin, 1e3*d2h, 1e3*d2h_pre, 1e3*h2d, 1e3*clone))
for parts, n in ((2, 512), (6, 70), (24, 70), (48, 70)):
    ps = [kv(n) for _ in range(parts)]
    c = t(lambda: [(torch.cat([p[i][0] for p in ps], 2), torch.cat([p[i][1] for p in ps], 2)) for i in range(36)])
    print("cat parts=%d n=%d total %d tok: %.2fms" % (parts, n, parts*n, 1e3*c))
