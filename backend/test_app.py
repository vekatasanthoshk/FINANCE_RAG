from fastapi.testclient import TestClient
from main import app

client = TestClient(app)

def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    print("Health check OK:", response.json())

def test_metrics():
    response = client.get("/metrics")
    assert response.status_code == 200
    print("Metrics OK:", response.json())

if __name__ == "__main__":
    print("Running tests...")
    test_health()
    test_metrics()
    print("All tests passed successfully.")
