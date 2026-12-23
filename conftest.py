# Ensure project root is on sys.path for `import src...`
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))