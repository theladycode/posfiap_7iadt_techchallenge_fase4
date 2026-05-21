"""Gera um dataset sintetico no formato YOLO para validar o pipeline.

Cada imagem contem 1-4 retangulos coloridos representando classes ficticias:
  0 - surgical_instrument (cinza)
  1 - anatomical_region   (rosa)
  2 - bleeding_indicator  (vermelho)
  3 - unexpected_object   (amarelo)

ATENCAO: dataset *sintetico*, sem qualquer realidade clinica. Serve apenas
para confirmar que o codigo de treino, inferencia e pipeline funcionam
fim-a-fim. NAO use para inferencia real em pacientes.

Uso:
    python scripts/generate_synthetic_dataset.py --output datasets/synthetic --num-images 200
"""

from __future__ import annotations

import argparse
import random
from pathlib import Path

import yaml
from PIL import Image, ImageDraw

CLASS_NAMES = [
    "surgical_instrument",
    "anatomical_region",
    "bleeding_indicator",
    "unexpected_object",
]
CLASS_COLORS = {
    0: (128, 128, 128),
    1: (255, 182, 193),
    2: (200, 30, 30),
    3: (255, 220, 0),
}


def _draw_sample(rng: random.Random, image_size: int = 640) -> tuple[Image.Image, list[str]]:
    img = Image.new("RGB", (image_size, image_size), color=(20, 20, 25))
    draw = ImageDraw.Draw(img)
    # Pinta um fundo "tecidoso" simples
    for _ in range(8):
        x1 = rng.randint(0, image_size - 50)
        y1 = rng.randint(0, image_size - 50)
        x2 = x1 + rng.randint(40, image_size - x1)
        y2 = y1 + rng.randint(40, image_size - y1)
        bg = (rng.randint(40, 70), rng.randint(20, 40), rng.randint(20, 40))
        draw.rectangle([x1, y1, x2, y2], fill=bg)

    labels: list[str] = []
    num_objects = rng.randint(1, 4)
    for _ in range(num_objects):
        cls = rng.choices([0, 1, 2, 3], weights=[3, 3, 1, 1])[0]
        w = rng.randint(40, 200)
        h = rng.randint(40, 200)
        x = rng.randint(0, image_size - w)
        y = rng.randint(0, image_size - h)
        draw.rectangle([x, y, x + w, y + h], fill=CLASS_COLORS[cls])
        cx = (x + w / 2) / image_size
        cy = (y + h / 2) / image_size
        bw = w / image_size
        bh = h / image_size
        labels.append(f"{cls} {cx:.6f} {cy:.6f} {bw:.6f} {bh:.6f}")
    return img, labels


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("datasets/synthetic"))
    parser.add_argument("--num-images", type=int, default=200)
    parser.add_argument("--val-ratio", type=float, default=0.2)
    parser.add_argument("--image-size", type=int, default=640)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    rng = random.Random(args.seed)
    out = args.output
    (out / "images" / "train").mkdir(parents=True, exist_ok=True)
    (out / "images" / "val").mkdir(parents=True, exist_ok=True)
    (out / "labels" / "train").mkdir(parents=True, exist_ok=True)
    (out / "labels" / "val").mkdir(parents=True, exist_ok=True)

    n_val = int(args.num_images * args.val_ratio)
    for i in range(args.num_images):
        split = "val" if i < n_val else "train"
        img, labels = _draw_sample(rng, image_size=args.image_size)
        name = f"sample_{i:05d}"
        img.save(out / "images" / split / f"{name}.jpg", quality=80)
        (out / "labels" / split / f"{name}.txt").write_text("\n".join(labels), encoding="utf-8")

    data_yaml = {
        "path": str(out.resolve()),
        "train": "images/train",
        "val": "images/val",
        "nc": len(CLASS_NAMES),
        "names": CLASS_NAMES,
    }
    (out / "data.yaml").write_text(yaml.safe_dump(data_yaml, sort_keys=False), encoding="utf-8")

    print(f"Geradas {args.num_images} imagens em {out} (val={n_val}, train={args.num_images - n_val}).")
    print(f"Use --data {out / 'data.yaml'} no script de treino.")


if __name__ == "__main__":
    main()
