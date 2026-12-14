"""Portable skill launcher; also supports plan, validate and evaluate subcommands."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ranker.cli import main

raise SystemExit(main())
