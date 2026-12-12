"""Garage listing with network membership."""


def test_garages_listed_with_network_flag(client):
    r = client.get("/api/garages")
    assert r.status_code == 200
    garages = r.json()
    assert len(garages) == 11
    by_id = {g["garage_id"]: g for g in garages}
    assert set(by_id) == {f"G-{i:02d}" for i in range(1, 12)}
    assert by_id["G-01"]["network"] is True
    assert by_id["G-02"]["network"] is False  # the only non-network garage in the data
    assert by_id["G-01"]["name"] == "Silk Board Motors"
    assert by_id["G-01"]["city"] == "Bengaluru"
