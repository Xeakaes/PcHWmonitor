import app as app_module


def test_tunnel_clients_get_separate_rate_limit_buckets():
    app_module._conn_attempts.clear()
    for _ in range(app_module._MAX_CONNS_PER_MIN):
        assert app_module._reserve_attempt("203.0.113.1") is not None
    assert app_module._reserve_attempt("203.0.113.1") is None
    assert app_module._reserve_attempt("203.0.113.2") is not None
    app_module._conn_attempts.clear()
