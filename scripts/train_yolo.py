"""Fine-tuning YOLOv8 a partir de um dataset YOLO.

Uso:
    python scripts/train_yolo.py --data datasets/synthetic/data.yaml --epochs 20
    python scripts/train_yolo.py --data /caminho/seu/dataset.yaml --weights yolov8s.pt --epochs 50

Para dataset real (rotulado por especialistas):
1. Estruture as imagens em images/train e images/val.
2. Estruture as labels (formato YOLO) em labels/train e labels/val.
3. Crie um `data.yaml` apontando para essas pastas e listando as classes.
4. Aponte `--data` para esse YAML.

ATENCAO: pesos resultantes nao constituem dispositivo medico.
"""

from __future__ import annotations

import argparse
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, required=True, help="Caminho para data.yaml")
    parser.add_argument("--weights", type=str, default="yolov8n.pt", help="Pesos iniciais (base)")
    parser.add_argument("--epochs", type=int, default=20)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--batch", type=int, default=8)
    parser.add_argument("--device", type=str, default="cpu", help="cpu | 0 | 0,1 | mps")
    parser.add_argument("--project", type=str, default="runs/train")
    parser.add_argument("--name", type=str, default="eva_yolo")
    parser.add_argument("--patience", type=int, default=10)
    args = parser.parse_args()

    if not args.data.exists():
        raise SystemExit(f"data.yaml nao encontrado: {args.data}")

    from ultralytics import YOLO

    model = YOLO(args.weights)
    model.train(
        data=str(args.data),
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=args.batch,
        device=args.device,
        project=args.project,
        name=args.name,
        patience=args.patience,
        verbose=True,
    )
    print("Treino concluido. Pesos em:", Path(args.project) / args.name / "weights" / "best.pt")
    print("Para usar na API, ajuste EVA_YOLO_WEIGHTS no .env apontando para o best.pt.")


if __name__ == "__main__":
    main()
