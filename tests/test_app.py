"""Unit tests for the visitor counter API, using an in-memory stand-in for Firestore."""
import sys
import types
import unittest
from pathlib import Path


class _Increment:
    def __init__(self, n):
        self.n = n


class _Doc:
    def __init__(self, store):
        self.store = store
        self.fail = False

    def set(self, data, merge=False):
        if self.fail:
            raise RuntimeError("firestore unavailable: secret-internal-detail")
        for key, value in data.items():
            if isinstance(value, _Increment):
                self.store[key] = self.store.get(key, 0) + value.n
            else:
                self.store[key] = value

    def get(self):
        store = self.store

        class Snap:
            def to_dict(self_inner):
                return dict(store)

        return Snap()


def _install_fake_firestore():
    doc = _Doc({})

    class _Client:
        def collection(self, name):
            assert name == "metrics"
            outer = self

            class Col:
                def document(self_inner, doc_id):
                    assert doc_id == "counter"
                    return doc

            return Col()

    firestore = types.ModuleType("google.cloud.firestore")
    firestore.Client = _Client
    firestore.Increment = _Increment
    cloud = types.ModuleType("google.cloud")
    cloud.firestore = firestore
    google = types.ModuleType("google")
    google.cloud = cloud
    sys.modules.update({"google": google, "google.cloud": cloud, "google.cloud.firestore": firestore})
    return doc


DOC = _install_fake_firestore()
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import main  # noqa: E402


class CounterTests(unittest.TestCase):
    def setUp(self):
        DOC.store.clear()
        DOC.fail = False
        self.client = main.app.test_client()

    def test_first_call_creates_document_and_returns_one(self):
        body = self.client.get("/api").get_json()
        self.assertEqual(body, {"status": "success", "visitor_count": 1})

    def test_each_call_increments_by_one(self):
        counts = [self.client.get("/api").get_json()["visitor_count"] for _ in range(5)]
        self.assertEqual(counts, [1, 2, 3, 4, 5])

    def test_root_and_api_routes_share_the_counter(self):
        self.client.get("/")
        self.assertEqual(self.client.get("/api").get_json()["visitor_count"], 2)

    def test_responses_are_never_cacheable(self):
        for path in ("/", "/api"):
            self.assertEqual(self.client.get(path).headers["Cache-Control"], "no-store")

    def test_errors_do_not_leak_internal_detail(self):
        DOC.fail = True
        response = self.client.get("/api")
        self.assertEqual(response.status_code, 500)
        self.assertNotIn("secret-internal-detail", response.get_data(as_text=True))
        self.assertEqual(response.headers["Cache-Control"], "no-store")


if __name__ == "__main__":
    unittest.main(verbosity=2)
