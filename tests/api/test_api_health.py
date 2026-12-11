# API: the open health endpoint used later by Docker and Kubernetes probes.

def test_health_endpoint_needs_no_token(client):
    response = client.get("/health")
    assert response.status_code == 200
