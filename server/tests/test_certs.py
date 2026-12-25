import base64
import hashlib
import sys
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import serialization

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from certs import load_or_create_cert  # noqa: E402


@pytest.fixture
def cert_dir(tmp_path):
    return tmp_path / "certs"


def test_cert_and_pin_are_stable_across_calls(cert_dir):
    cert1, key1, pin1 = load_or_create_cert(cert_dir, "host", "192.168.1.50")
    cert_bytes_before = cert1.read_bytes()
    key_bytes_before = key1.read_bytes()

    cert2, key2, pin2 = load_or_create_cert(cert_dir, "host", "192.168.1.50")

    assert cert1 == cert2 and key1 == key2
    assert pin1 == pin2
    assert cert2.read_bytes() == cert_bytes_before
    assert key2.read_bytes() == key_bytes_before


def test_pin_matches_independent_spki_hash(cert_dir):
    cert_path, _, pin = load_or_create_cert(cert_dir, "host", "192.168.1.50")

    cert = x509.load_pem_x509_certificate(cert_path.read_bytes())
    spki_der = cert.public_key().public_bytes(
        encoding=serialization.Encoding.DER,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    expected = "sha256/" + base64.b64encode(hashlib.sha256(spki_der).digest()).decode()

    assert pin == expected
    assert pin.startswith("sha256/")


def test_san_includes_lan_ip(cert_dir):
    cert_path, _, _ = load_or_create_cert(cert_dir, "host", "192.168.1.50")

    cert = x509.load_pem_x509_certificate(cert_path.read_bytes())
    san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    ips = [str(ip) for ip in san.get_values_for_type(x509.IPAddress)]

    assert "192.168.1.50" in ips
