from io import BytesIO
from urllib.parse import parse_qs, urlsplit

def test_disk_storage(tmp_path, monkeypatch):
    from app.storage import get_storage
    monkeypatch.setenv("LAB_MEDIA", str(tmp_path))
    store = get_storage()
    store.upload(BytesIO(b"%PDF-test"), "resources/course/a", "application/pdf")
    with store.open("resources/course/a") as stream:
        assert stream.read() == b"%PDF-test"
    url = urlsplit(store.access_url("resources/course/a"))
    params = parse_qs(url.query)
    name = url.path.split("/")[-1]
    until = int(params["until"][0])
    assert get_storage().sign(name, until) == params["signature"][0]
    assert store.sign(name, until + 1) != params["signature"][0]
