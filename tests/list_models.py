"""List cached local embedding model directories without contacting any provider."""
from pathlib import Path

if __name__ == "__main__":
    root = Path.home() / ".cache" / "huggingface" / "hub"
    for path in sorted(root.glob("models--*")):
        print(path.name)
