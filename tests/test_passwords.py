from app.infrastructure.security import hash_password, verify_password


def test_hash_y_verificacion():
    password_hash = hash_password("ClaveSegura123")
    assert password_hash != "ClaveSegura123"
    assert password_hash.startswith("$argon2")
    assert verify_password(password_hash, "ClaveSegura123") is True
    assert verify_password(password_hash, "otra") is False


def test_hash_invalido_no_lanza_error():
    assert verify_password("esto-no-es-un-hash", "cualquiera") is False
