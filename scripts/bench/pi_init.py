"""Retired standalone adapter. Setup is now gated, scoped and metered by ab_bench.py."""
if __name__ == "__main__":
    raise SystemExit("Use ab_bench.py --prepare to preview initialization. An explicit --live "
                     "and --max-sessions N are required before starting any setup session.")
