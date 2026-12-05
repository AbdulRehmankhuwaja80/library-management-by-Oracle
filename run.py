"""Entry point for running the Library Management System Flask application."""

import sys
from app import create_app
from app.database import DatabaseConfigurationError, DatabaseConnectionError

try:
    app = create_app()
except (DatabaseConfigurationError, DatabaseConnectionError) as exc:
    print(f"\n[DATABASE ERROR] {exc}\n", file=sys.stderr)
    sys.exit(1)

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=app.config.get("DEBUG", False))
