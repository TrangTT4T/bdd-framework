"""Bind every .feature file of the selected project (--project / BDD_PROJECT) to pytest."""

from pytest_bdd import scenarios

from bddkit.plugins.core import active_settings

scenarios(str(active_settings().project.features_dir))
