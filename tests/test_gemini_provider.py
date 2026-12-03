from cfi.ai.providers.gemini import analyze_feedback


class FakeResponse:
    def raise_for_status(self):
        return None

    def json(self):
        return {"candidates": [{"content": {"parts": [{"text": (
            '{"summary":"Slow service is mentioned",'
            '"themes":[{"name":"Service","evidence_ids":["fb-1","invented-id"],'
            '"frequency_estimate":1,"confidence":0.8}],'
            '"observed_patterns":[],"hypotheses":[],"limitations":[]}'
        )}]}}]}


def test_gemini_adapter_filters_nonexistent_evidence(monkeypatch):
    monkeypatch.setattr("cfi.ai.providers.gemini.httpx.post", lambda *args, **kwargs: FakeResponse())
    result = analyze_feedback(
        [{"id": "fb-1", "text": "slow service"}],
        api_key="test-key",
        model="gemini-test",
    )
    assert result["themes"][0]["evidence_ids"] == ["fb-1"]
    assert result["records_covered"] == 1
    assert result["provider"] == "gemini"
