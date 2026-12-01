"""Allow ``python -m glossolalia``."""

from glossolalia.app.main import main

if __name__ == "__main__":
    raise SystemExit(main())
