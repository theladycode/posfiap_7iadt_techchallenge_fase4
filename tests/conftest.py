"""Configuracao compartilhada de testes."""

from __future__ import annotations

import os
import sys
from pathlib import Path

# Garante que `import eva` funciona quando os testes rodam fora do package
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

# Forca Azure mock e diretorios temporarios
os.environ.setdefault("EVA_AZURE_MODE", "mock")
os.environ.setdefault("EVA_DATA_DIR", str(ROOT / "data" / "test"))
os.environ.setdefault("EVA_REPORT_DIR", str(ROOT / "data" / "test" / "reports"))
os.environ.setdefault("EVA_AUDIT_LOG", str(ROOT / "data" / "test" / "audit.log"))
