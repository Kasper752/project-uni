import os

os.environ["ARGMAP_HOSTS"] = "testserver"  # the Host sent by FastAPI's TestClient
for name in ("ARGMAP_PUBLIC", "ARGMAP_ACCESS_CODE"):  # the developer's own settings must not affect the tests
    os.environ.pop(name, None)
