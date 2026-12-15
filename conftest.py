"""Root conftest: plugin registration only. Logic lives in bddkit/ (pure) and bddkit/plugins/."""

pytest_plugins = [
    "bddkit.plugins.core",
    "bddkit.plugins.app",
    "bddkit.plugins.reporting",
    "bddkit.steps.generic",
]
