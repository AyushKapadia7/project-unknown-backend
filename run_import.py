"""Local runner: load an EP file via DesignService and print a summary.

Usage:
    python run_import.py <ep_file> <hook_count>

Example:
    python run_import.py samples/PTD021-2688-1.ep 2688

Output:
    - Prints design info (warp_count, pick_count, metadata).
    - Prints a small sample of decoded picks for visual inspection.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from jacquard.services.design_service import DesignService


def main() -> None:
    if len(sys.argv) != 3:
        print("Usage: python run_import.py <ep_file> <hook_count>")
        sys.exit(1)

    ep_path = Path(sys.argv[1])
    try:
        hook_count = int(sys.argv[2])
    except ValueError:
        print(f"Error: hook_count must be an integer, got '{sys.argv[2]}'")
        sys.exit(1)

    print(f"Loading: {ep_path}")
    print(f"Hook count: {hook_count}")

    svc = DesignService.from_ep(ep_path, hook_count)
    info = svc.get_design_info()

    print()
    print(json.dumps(info, indent=2))

    # Show a small sample: first 3 picks, first 40 hooks.
    sample_picks = svc.get_picks(start_pick=0, count=3)
    print()
    print(f"Sample — first 3 picks, first 40 hooks (of {hook_count}):")
    for i, row in enumerate(sample_picks):
        bits = "".join(str(b) for b in row[:40])
        ones = sum(row)
        print(f"  pick {i}: {bits}...  ({ones}/{hook_count} raised)")


if __name__ == "__main__":
    main()
