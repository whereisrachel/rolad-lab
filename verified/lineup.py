"""Create the locked preregistration for a second-seat comparison."""

import argparse
import hashlib
import json
import os
from pathlib import Path


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def freeze(root, ck, output, split, assets):
    def snap(n):
        if n == 2226:
            return ck / "best.pt"
        if n == 2634:
            return ck / "gpu_1798085982_2634.3M.pt"
        (x,) = ck.glob(f"gpu_*_{n}.*M.pt")
        return x

    models = dict(
        incumbent=[2226],
        early=[1300],
        mid=[1900],
        late=[2634],
        recent=[2400, 2450, 2500, 2550, 2600, 2634],
        wide=[1900, 2000, 2100, 2200, 2226, 2300, 2400, 2500, 2634],
    )
    styles = {
        "o_elfnote": ("late", "incumbent"),
        "o_angelechy": ("recent", "wide"),
        "o_ladritual": ("late", "late"),
        "o_toon": ("wide", "late"),
        "o_typhoon": ("wide", "incumbent"),
    }
    plan = dict(
        split=split,
        n=20,
        workers=5,
        primary="going second, revised vs incumbent against same challenge panel",
        base="incumbent",
        routes={f: [["early", "mid"], [p], [q]] for f, (p, q) in styles.items()},
        models={k: {snap(n).name: digest(snap(n)) for n in series} for k, series in models.items()},
        budget=dict(worlds=2, attempts=6, width=2, depth=32, extra=0, seed=75193),
        code={
            p: digest(root / "verified" / p) for p in ("arena.py", "paired.py", "pool.py", "search.py")
        },
        assets=assets,
    )
    output.mkdir(parents=True, exist_ok=False)
    (output / "plan.json").write_text(json.dumps(plan, indent=2))
    print(digest(output / "plan.json"))


if __name__ == "__main__":
    import arena as a

    p = argparse.ArgumentParser()
    p.add_argument("folder", type=Path)
    p.add_argument("--split", required=True)
    k = p.parse_args()
    folder = k.folder.resolve()
    ck = Path(os.environ["ROLAD_CK"]).resolve()
    a.init(os.environ["ROLAD_RUN"])
    freeze(Path(__file__).resolve().parents[1], ck, folder, k.split, a.ASSETS)
