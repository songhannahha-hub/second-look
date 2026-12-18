import pytest

from secondlook.capacity import Inventory
from secondlook.cases import examples


@pytest.fixture(scope="session")
def mini():
    return Inventory("mini")


@pytest.fixture(scope="session")
def threads():
    return {k: v[1] for k, v in examples().items()}
