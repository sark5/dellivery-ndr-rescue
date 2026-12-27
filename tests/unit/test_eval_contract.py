from app.main import app

def test_eval_start_endpoint_registered():

    paths = app.openapi()["paths"]

    assert "/api/eval/conversations" in paths

    assert (
        "post"
        in paths["/api/eval/conversations"]
    )

def test_eval_message_endpoint_registered():

    path = "/api/eval/conversations/{conversation_id}/messages"

    paths = app.openapi()["paths"]

    assert path in paths

    assert "post" in paths[path]