"""Hermetic acquisition tests; never call external services or write committed data."""
import importlib.util
from pathlib import Path
import requests
import pandas as pd
import pytest


def module(path, name):
    spec = importlib.util.spec_from_file_location(name, Path(path))
    instance = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(instance)
    return instance


eea = module("data/eea/fetch_eea.py", "eea_fetch_test")
iea = module("data/iea/fetch_iea.py", "iea_fetch_test")


class Response:
    def __init__(self, value=None, status=200):
        self.value, self.status = value, status
    def raise_for_status(self):
        if self.status >= 400:
            raise requests.HTTPError(f"HTTP {self.status}")
    def json(self):
        return self.value


class EeaSession:
    def __init__(self, replies):
        self.replies = iter(replies)
    def post(self, url, data, timeout):
        return next(self.replies)


def test_eea_pagination_and_empty_last_page():
    s = EeaSession([Response({"results": [{"year": 2025, "regs": 3}]}),
                    Response({"results": []})])
    assert eea.run("SELECT", page_size=1, session=s, pause=0) == [{"year": 2025, "regs": 3}]


@pytest.mark.parametrize("reply", [Response({"not_results": []}),
                                     Response({"results": "bad"}),
                                     Response(status=503)])
def test_eea_bad_response_fails_without_empty_success(reply):
    with pytest.raises(SystemExit, match="EEA data service"):
        eea.run("SELECT", session=EeaSession([reply]), retries=1, pause=0)


class IeaSession:
    def __init__(self, *, error=None, empty=False):
        self.error, self.empty = error, empty
    def get(self, url, params, timeout):
        if self.error:
            return Response(status=self.error)
        region, category = params["region"], params["category"]
        if region == "European Union" and category != "Historical":
            return Response([])
        if self.empty:
            return Response([])
        return Response([{"region": region, "category": category,
                          "parameter": "EV sales", "mode": "Cars", "powertrain": "EV",
                          "year": 2025, "unit": "Vehicles", "value": 1.0}])


def test_iea_expected_empty_eu_projections_are_acceptable():
    output = iea.fetch(IeaSession())
    assert len(output) == 4  # Europe: 3 categories; EU: only history
    assert set(output.region) == {"Europe", "European Union"}


def test_iea_unexpected_empty_historical_records_fail():
    with pytest.raises(ValueError, match="unexpected empty"):
        iea.fetch(IeaSession(empty=True))


def test_iea_http_errors_do_not_create_output():
    with pytest.raises(requests.HTTPError):
        iea.fetch(IeaSession(error=503))


def test_iea_rejects_bad_metadata():
    class BadSession:
        def get(self, url, params, timeout):
            return Response([{"region": "wrong", "category": params["category"],
                              "parameter": "EV sales", "mode": "Cars", "powertrain": "EV",
                              "year": 2025, "unit": "Vehicles", "value": 2}])
    with pytest.raises(ValueError, match="metadata mismatch"):
        iea.fetch(BadSession())
