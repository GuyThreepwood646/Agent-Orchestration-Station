"""pytest does not run this suite: its tests call os._exit and stop after the first file, so a pytest run
reports a false green. Run the whole suite with: python tests/run_all.py"""
import pytest

collect_ignore_glob = ["test_*.py"]


def pytest_collection_finish(session):
    pytest.exit("pytest does not run the AOS suite (tests/ files are scripts). Use: python tests/run_all.py", returncode=1)
