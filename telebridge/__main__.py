"""Allow ``python -m telebridge`` to run the CLI."""

from .cli import main

raise SystemExit(main())
