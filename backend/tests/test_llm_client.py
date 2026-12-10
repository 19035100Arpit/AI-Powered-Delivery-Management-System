from app.llm import client


def test_client_is_reused_per_connection_configuration(monkeypatch):
    created = []

    def fake_openai(base_url=None, api_key=None):
        instance = object()
        created.append((base_url, api_key, instance))
        return instance

    client._client_for_config.cache_clear()
    monkeypatch.setattr(client, "OpenAI", fake_openai)
    monkeypatch.setattr(client.settings, "llm_base_url", "https://llm.example.invalid")
    monkeypatch.setattr(client.settings, "llm_api_key", "test-key")
    try:
        first = client.get_client()
        assert client.get_client() is first
        assert len(created) == 1

        monkeypatch.setattr(client.settings, "llm_base_url", "https://other.example.invalid")
        assert client.get_client() is not first
        assert len(created) == 2
    finally:
        client._client_for_config.cache_clear()
